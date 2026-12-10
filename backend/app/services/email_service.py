import httpx
import logging
from app.config import settings
from app.services.suppression_service import is_suppressed, marketing_footer
from app.services.bounce_service import is_marketing_suspended
from app.services.pre_send_check import check_email

logger = logging.getLogger(__name__)

RESEND_EU_URL = "https://api.eu.resend.com/emails"

# "marketing" viene bloccato se il destinatario è nella lista "non contattare" (F1).
# "service" (fatture, proposte, notifiche interne) passa sempre.
# Il default è "marketing": ogni invio di servizio deve dichiararlo esplicitamente.
CATEGORY_MARKETING = "marketing"
CATEGORY_SERVICE = "service"


async def send_email(
    to: str,
    subject: str,
    html: str,
    reply_to: str = None,
    attachments: list[dict] | None = None,
    idempotency_key: str | None = None,
    category: str = CATEGORY_MARKETING,
) -> str | None:
    """Invia email tramite Resend API EU. Ritorna l'ID email o None se fallisce.

    attachments: [{"filename": str, "content": base64_str}] (Resend format).
    idempotency_key: stessa chiave = nessun doppio invio da Resend per 24 ore.
    category: CATEGORY_MARKETING (default, controlla la lista "non contattare")
              oppure CATEGORY_SERVICE (comunicazioni di servizio).
    """
    result = await send_email_ex(
        to, subject, html,
        reply_to=reply_to, attachments=attachments, idempotency_key=idempotency_key,
        category=category,
    )
    return result.get("id") if result.get("ok") else None


async def send_email_ex(
    to: str,
    subject: str,
    html: str,
    reply_to: str = None,
    attachments: list[dict] | None = None,
    idempotency_key: str | None = None,
    category: str = CATEGORY_MARKETING,
) -> dict:
    """
    Invio email con esito strutturato per l'agent.

    Unico punto di controllo F1: gli invii marketing a un indirizzo in lista
    "non contattare" non partono. I messaggi di servizio non vengono bloccati.

    Returns: {ok, id, mock, error, from, suppressed?}
    """
    if category not in (CATEGORY_MARKETING, CATEGORY_SERVICE):
        raise ValueError(f"category sconosciuta: {category!r}")

    if category == CATEGORY_MARKETING and await is_suppressed(to):
        logger.info("[EMAIL] Bloccato invio marketing a %s (lista non contattare)", to)
        return {
            "ok": False, "id": None, "mock": False, "suppressed": True,
            "error": "Destinatario in lista non contattare",
            "from": settings.EMAIL_FROM,
        }

    if category == CATEGORY_MARKETING and await is_marketing_suspended():
        # F2: bounce rate oltre soglia — invii marketing sospesi globalmente
        logger.info("[EMAIL] Bloccato invio marketing a %s (marketing sospeso)", to)
        return {
            "ok": False, "id": None, "mock": False, "suppressed": True,
            "error": "Invii marketing sospesi: bounce rate oltre la soglia",
            "from": settings.EMAIL_FROM,
        }

    if category == CATEGORY_MARKETING:
        # F4: controllo deterministico pre-invio (no AI)
        violations = await check_email(to, subject, html)
        if violations:
            logger.info("[EMAIL] Bloccato invio marketing a %s (F4): %s", to, violations)
            return {
                "ok": False, "id": None, "mock": False,
                "error": "Controllo pre-invio (F4): " + "; ".join(violations),
                "from": settings.EMAIL_FROM,
            }

    if not settings.RESEND_API_KEY or settings.RESEND_API_KEY.startswith("re_fake"):
        logger.info(f"[EMAIL MOCK] to={to} subject={subject} attachments={len(attachments or [])}")
        return {"ok": True, "id": "mock-email-id", "mock": True, "error": None, "from": settings.EMAIL_FROM}

    payload = {
        "from": settings.EMAIL_FROM,
        "to": [to],
        "subject": subject,
        "html": html,
    }
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        payload["attachments"] = attachments

    headers = {"Authorization": f"Bearer {settings.RESEND_API_KEY}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                RESEND_EU_URL,
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            return {
                "ok": True,
                "id": resp.json().get("id"),
                "mock": False,
                "error": None,
                "from": settings.EMAIL_FROM,
            }
    except Exception as exc:
        logger.error(f"Errore invio email a {to}: {exc}")
        return {"ok": False, "id": None, "mock": False, "error": str(exc), "from": settings.EMAIL_FROM}


async def send_welcome_email(lead: dict) -> str | None:
    first_name = lead.get("firstName") or "Ciao"
    body = f"""
        <p>Ciao {first_name},</p>
        <p>grazie per aver scaricato il nostro Playbook sull'automazione AI per studi legali e professionisti.</p>
        <p>Trovi il download al link: <a href="https://crm.aichainsolutions.net/downloads/aichain-playbook.pdf">Scarica Playbook</a></p>
        <p>Se hai domande o vuoi scoprire come AiChain può aiutare il tuo studio,
        <a href="https://crm.aichainsolutions.net/forms/booking">prenota una demo gratuita</a>.</p>
        <p>A presto,<br>Il team AiChain Solutions</p>
        """
    body += marketing_footer(lead["email"], source="welcome")
    return await send_email(
        to=lead["email"],
        subject="Ecco il tuo AiChain Playbook",
        html=body,
        category=CATEGORY_MARKETING,
    )


async def send_sequence_email(lead_id: str, sequence: str, step: int = 0) -> bool:
    """
    Invia (o mette in outbox) uno step di sequenza a un lead.

    `sequence` è l'id della sequenza, `step` l'indice dello step. Delega a
    `email_sequence_service._deliver_step`, unico punto di invio: così valgono
    dedup, opt-out, suppression, outbox (F14) e retry (P4). Ritorna True se lo
    step è stato inviato, accodato o già inviato in precedenza.
    """
    from app.services import email_sequence_service as seq_service

    seq = await seq_service.get_sequence(sequence)
    if not seq:
        logger.warning("[SEQUENCE] sequenza %s non trovata", sequence)
        return False

    enrollment = next(
        (e for e in (seq.get("enrollments") or []) if e.get("leadId") == lead_id),
        None,
    )
    if not enrollment:
        logger.warning("[SEQUENCE] nessuna iscrizione del lead %s nella sequenza %s", lead_id, sequence)
        return False

    outcome = await seq_service._deliver_step(sequence, enrollment["id"], step)
    logger.info("[SEQUENCE] lead=%s sequence=%s step=%s -> %s", lead_id, sequence, step, outcome)
    return outcome in ("sent", "queued", "done")


async def send_sales_notification(lead: dict) -> str | None:
    """Notifica al team sales di un nuovo lead entrante."""
    return await send_email(
        to=settings.EMAIL_FROM,
        subject=f"[CRM] Nuovo lead: {lead.get('email')}",
        html=f"""
        <p>Nuovo lead registrato nel CRM:</p>
        <ul>
            <li><b>Email:</b> {lead.get('email')}</li>
            <li><b>Nome:</b> {lead.get('firstName', '')} {lead.get('lastName', '')}</li>
            <li><b>Azienda:</b> {lead.get('companyName', 'N/D')}</li>
            <li><b>Fonte:</b> {lead.get('source', 'N/D')}</li>
        </ul>
        """,
        category=CATEGORY_SERVICE,
    )
