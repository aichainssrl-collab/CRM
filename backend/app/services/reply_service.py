"""
F15 — Gestione risposte email.

Le risposte in arrivo (webhook Resend `email.received`) vengono classificate
in modo deterministico (no AI), fermano le sequenze del mittente e — in caso
di opt-out o richiesta di prezzo/contratto — passano a un umano.

Classifiche: interested, objection, not_now, opt_out, out_of_office, bounce,
other. Il testo quotato e gli URL (es. link di disiscrizione nei footer)
vengono ignorati prima del confronto per evitare falsi positivi.
"""
import html as html_lib
import logging
import re
from typing import Optional

import httpx

from app.config import settings
from app.services.db_service import db, new_id, utcnow, _to_dict
from app.services.suppression_service import (
    REASON_UNSUBSCRIBED,
    add_suppression,
    normalize_email,
)

logger = logging.getLogger(__name__)

RESEND_EU_BASE = "https://api.eu.resend.com"

CLASS_INTERESTED = "interested"
CLASS_OBJECTION = "objection"
CLASS_NOT_NOW = "not_now"
CLASS_OPT_OUT = "opt_out"
CLASS_OUT_OF_OFFICE = "out_of_office"
CLASS_BOUNCE = "bounce"
CLASS_OTHER = "other"

CLASSIFICATIONS = (
    CLASS_INTERESTED,
    CLASS_OBJECTION,
    CLASS_NOT_NOW,
    CLASS_OPT_OUT,
    CLASS_OUT_OF_OFFICE,
    CLASS_BOUNCE,
    CLASS_OTHER,
)

# Ordine di priorità: le risposte automatiche spesso contengono nei footer
# frasi di disiscrizione, quindi out_of_office va valutato prima di opt_out.
_RULES: list[tuple[str, tuple[str, ...]]] = [
    (CLASS_OUT_OF_OFFICE, (
        "fuori ufficio", "out of office", "out-of-office", "in vacanza",
        "non sarò in ufficio", "assente fino", "risposta automatica",
        "automatic reply", "auto-reply", "autoreply", "auto reply",
        "sono fuori sede", "non sono raggiungibile",
    )),
    (CLASS_BOUNCE, (
        "mailer-daemon", "mail delivery subsystem", "undelivered",
        "delivery status notification", "impossibile recapitare",
        "delivery has failed", "returned mail", "address not found",
        "destinatario sconosciuto", "mailbox unavailable",
    )),
    (CLASS_OPT_OUT, (
        "non contattarmi", "non contattatemi", "cancellatemi", "cancellami",
        "eliminatemi", "elimina il mio indirizzo", "cancellate il mio",
        "toglietemi", "non voglio più ricevere", "disiscrivimi",
        "disiscrivetemi", "cancellarmi dalla",
        "unsubscribe", "opt-out", "opt out", "remove me", "remove my",
        "remove this email", "remove my email", "stop emailing",
        "stop sending", "do not contact", "no more emails",
    )),
    (CLASS_NOT_NOW, (
        "non ora", "non adesso", "più avanti", "più tardi", "riprova",
        "tra qualche mese", "non è il momento", "non è questo il momento",
        "not now", "not right now", "maybe later", "another time",
        "next quarter", "next month", "get back to me later",
    )),
    (CLASS_OBJECTION, (
        "non sono interessato", "non siamo interessati", "non mi interessa",
        "non ci serve", "non fa per noi", "già un fornitore", "abbiamo già",
        "costa troppo", "troppo costoso", "non abbiamo budget", "budget",
        "not interested", "no thanks", "we already have", "too expensive",
        "no budget", "not a fit",
    )),
    (CLASS_INTERESTED, (
        "interessato", "interessata", "mi interessa", "sarei interessato",
        "vorrei saperne di più", "maggiori informazioni", "mandatemi",
        "fissiamo", "possiamo parlare", "chiamatemi", "parliamone",
        "interested", "tell me more", "send me more", "call me",
        "let's talk", "sounds interesting", "more information",
    )),
]

# Richiesta di prezzo/contratto → la conversazione passa a un umano.
_NEEDS_HUMAN = (
    "prezzo", "prezzi", "preventivo", "quotazione", "listino", "quanto costa",
    "quanto costano", "contratto", "proposta commerciale",
    "pricing", "price", "quote", "quotation", "contract", "how much",
    "chiamatemi", "call me", "fissiamo", "possiamo parlare", "parliamone",
    "schedule a call", "book a call", "organizziamo una call",
)

_QUOTE_MARKERS = (
    "-----messaggio originale-----", "original message", "il giorno ",
    "in data ", "on ", "ha scritto:", "wrote:", "da:", "inviato:", "sent from my",
)

_TAG_RE = re.compile(r"<[^>]+>")
_URL_RE = re.compile(r"https?://\S+|www\.\S+")
_WS_RE = re.compile(r"\s+")


def _clean_text(subject: str, body: str) -> str:
    """Testo confrontabile: niente HTML, URL, citazioni o righe quotate."""
    text = html_lib.unescape(body or "")
    text = _TAG_RE.sub(" ", text)
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith(">") or stripped.startswith("|"):
            continue
        low = stripped.lower()
        if any(low.startswith(m) for m in _QUOTE_MARKERS):
            break
        kept.append(stripped)
    text = " ".join(kept)
    text = _URL_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip().lower()
    subject_clean = _URL_RE.sub(" ", (subject or "").lower())
    return f"{subject_clean} {text}".strip()


def classify_reply(subject: str, body: str) -> tuple[str, bool]:
    """
    Classificazione deterministica di una risposta.
    Ritorna (classification, needs_human).
    """
    text = _clean_text(subject, body)
    classification = CLASS_OTHER
    for label, phrases in _RULES:
        if any(p in text for p in phrases):
            classification = label
            break
    needs_human = any(p in text for p in _NEEDS_HUMAN)
    return classification, needs_human


async def fetch_received_email(email_id: str) -> dict:
    """
    Recupera corpo e intestazioni di una email ricevuta (il webhook Resend
    porta solo i metadati). Con chiave finta/mock non si chiama Resend.
    """
    key = settings.RESEND_API_KEY or ""
    if not key or key.startswith("re_fake"):
        return {}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                f"{RESEND_EU_BASE}/emails/receiving/{email_id}",
                headers={"Authorization": f"Bearer {key}"},
            )
            if resp.status_code != 200:
                logger.warning("[REPLY] retrieve %s -> HTTP %s", email_id, resp.status_code)
                return {}
            return resp.json() or {}
    except Exception:
        logger.exception("[REPLY] retrieve %s fallita", email_id)
        return {}


async def handle_inbound(data: dict, *, text: str = "") -> dict:
    """
    Gestisce una email ricevuta: classifica, registra, ferma le sequenze,
    applica l'opt-out e apre il passaggio a umano quando richiesto.

    `text` (facilitazione per i test) sostituisce il corpo recuperato via API.
    """
    raw_from = (data.get("from") or "").strip()
    # L'API può restituire "Nome <a@b.it>": tiene solo l'indirizzo.
    if "<" in raw_from and raw_from.endswith(">"):
        raw_from = raw_from.split("<", 1)[1].rsplit(">", 1)[0]
    from_email = normalize_email(raw_from)
    subject = data.get("subject") or ""

    body = text
    if not body:
        fetched = await fetch_received_email(data.get("email_id") or "")
        body = fetched.get("text") or fetched.get("html") or ""
        if not subject:
            subject = fetched.get("subject") or ""

    classification, needs_human = classify_reply(subject, body)

    lead = None
    if from_email:
        lead = await db["leads"].find_one({"email": from_email, "deletedAt": None})

    now = utcnow()
    doc = {
        "_id": new_id(),
        "emailId": data.get("email_id"),
        "messageId": data.get("message_id"),
        "leadId": lead.get("_id") if lead else None,
        "fromEmail": from_email or None,
        "to": data.get("to") or [],
        "subject": subject,
        "textSnippet": (body or "")[:500],
        "classification": classification,
        "needsHuman": needs_human,
        "source": "resend:received",
        "createdAt": now,
        "deletedAt": None,
    }
    await db["email_replies"].insert_one(doc)

    stopped = []
    if from_email:
        from app.services.bounce_service import _stop_enrollments
        # Qualsiasi risposta ferma le sequenze; una auto-reply "fuori ufficio"
        # o un rimbalzo mettono solo in pausa, così l'iscrizione è ripristinabile.
        final = classification not in (CLASS_OUT_OF_OFFICE, CLASS_BOUNCE)
        stopped = await _stop_enrollments(from_email, final=final)
        await _cancel_pending_outbox(from_email)

    if classification == CLASS_OPT_OUT and from_email:
        await add_suppression(
            from_email,
            reason=REASON_UNSUBSCRIBED,
            source="reply:opt_out",
            lead_id=(lead or {}).get("_id") or "",
        )
        await _notify_admins(
            "Opt-out da risposta email",
            f"{from_email} ha chiesto di non essere più contattato.",
            kind="warning",
        )

    if lead:
        try:
            from app.services.activity_service import append_activity
            await append_activity(lead["_id"], {
                "type": "email_reply",
                "description": f"Risposta email ({classification}): {(body or '')[:120]}",
                "userId": "system",
            })
        except Exception:
            logger.exception("[REPLY] activity log fallita")

    task_id = None
    if needs_human and lead:
        task_id = await _handoff_to_human(lead, subject, body, classification)

    logger.info(
        "[REPLY] da %s classificata %s (needs_human=%s, lead=%s)",
        from_email, classification, needs_human, (lead or {}).get("_id"),
    )
    result = _to_dict(doc)
    result.update({"ok": True, "stoppedEnrollments": len(stopped), "taskId": task_id})
    return result


async def _cancel_pending_outbox(email: str) -> int:
    """Le email in attesa di approvazione per un contatto che ha risposto non vanno più inviate."""
    result = await db["email_outbox"].update_many(
        {"to": email, "status": "pending", "deletedAt": None},
        {"$set": {"status": "cancelled", "updatedAt": utcnow(), "decidedAt": utcnow()}},
    )
    return result.modified_count


async def _handoff_to_human(lead: dict, subject: str, body: str, classification: str) -> Optional[str]:
    """Prezzo o contratto in domanda: la conversazione passa a un umano (task + notifica)."""
    from datetime import timedelta

    from app.schemas.task import TaskCreate
    from app.services.task_service import create_task

    now = utcnow()
    data = TaskCreate(
        title=f"Risposta email: {subject[:80] or classification}",
        description=f"Richiesta di prezzo/contratto da {lead.get('email')}: {(body or '')[:300]}",
        type="call",
        priority="high",
        dueDate=now + timedelta(days=2),
        assignedTo=lead.get("assignedTo") or "system",
    )
    task = await create_task(lead["_id"], data, created_by="system")
    await _notify_admins(
        "Risposta che richiede un umano",
        f"{lead.get('email')} ha scritto: {(body or '')[:160]}",
        kind="info",
    )
    return task.get("id")


async def _notify_admins(title: str, body: str, kind: str = "info") -> None:
    from app.services.notification_service import create_notification

    async for user in db["users"].find({"role": "admin", "isActive": True}, {"_id": 1}):
        try:
            await create_notification(user["_id"], title, body, kind=kind)
        except Exception:
            logger.exception("[REPLY] notifica a %s fallita", user["_id"])


async def list_replies(
    classification: Optional[str] = None,
    lead_id: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    query: dict = {"deletedAt": None}
    if classification:
        query["classification"] = classification
    if lead_id:
        query["leadId"] = lead_id
    cursor = db["email_replies"].find(query).sort("createdAt", -1).skip(offset).limit(min(limit, 200))
    return [_to_dict(d) async for d in cursor]


async def get_reply(reply_id: str) -> Optional[dict]:
    doc = await db["email_replies"].find_one({"_id": reply_id, "deletedAt": None})
    return _to_dict(doc) if doc else None
