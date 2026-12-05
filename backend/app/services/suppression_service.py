"""
Lista "non contattare" (F1) — soppressione globale degli invii marketing.

Un indirizzo in questa lista NON riceve email marketing (sequenze, welcome,
invii dell'agente). Le comunicazioni di servizio (fatture, proposte, report
interni) non vengono bloccate.

Dopo una cancellazione GDPR l'indirizzo non resta in chiaro: resta solo
l'hash, sufficiente a impedire nuovi invii marketing allo stesso indirizzo.
"""
import base64
import hashlib
import hmac
import json
import logging
from typing import Optional

from app.config import settings
from app.services.db_service import db, new_id, utcnow, _to_dict

logger = logging.getLogger(__name__)

# Motivi ammessi (campo "reason")
REASON_UNSUBSCRIBED = "unsubscribed"      # disiscrizione dal destinatario
REASON_MANUAL = "manual"                  # inserita da un utente CRM
REASON_GDPR_ERASURE = "gdpr_erasure"      # cancellazione GDPR Art.17
REASON_COMPLAINT = "complaint"            # reclamo/rimbalzo segnalato
REASON_BOUNCE = "bounce"                  # rimbalzo permanente (Resend)

_TOKEN_SEPARATOR = "."


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def email_hash(email: str) -> str:
    """Chiave di confronto: l'hash sopravvive alla cancellazione dell'email."""
    return hashlib.sha256(normalize_email(email).encode("utf-8")).hexdigest()


def _sign(payload_b64: str) -> str:
    secret = (settings.UNSUBSCRIBE_SECRET or "").encode("utf-8")
    return hmac.new(secret, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()


def build_unsubscribe_url(email: str, source: str = "",
                          enrollment_id: str = "") -> str:
    """URL di disiscrizione da inserire nelle email marketing."""
    payload = {"e": normalize_email(email)}
    if source:
        payload["s"] = source
    if enrollment_id:
        payload["enr"] = enrollment_id
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    payload_b64 = base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")
    token = f"{payload_b64}{_TOKEN_SEPARATOR}{_sign(payload_b64)}"
    base = settings.PUBLIC_BASE_URL.rstrip("/")
    return f"{base}/api/v1/public/unsubscribe?token={token}"


def verify_unsubscribe_token(token: str) -> Optional[dict]:
    """Ritorna il payload del token, oppure None se non valido."""
    if not token or _TOKEN_SEPARATOR not in token:
        return None
    payload_b64, signature = token.rsplit(_TOKEN_SEPARATOR, 1)
    if not payload_b64 or not signature:
        return None
    if not hmac.compare_digest(_sign(payload_b64), signature):
        return None
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        return json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except Exception:
        logger.warning("[SUPPRESSION] Token unsubscribe non decodificabile")
        return None


async def is_suppressed(email: str) -> bool:
    """True se l'indirizzo è nella lista "non contattare"."""
    h = email_hash(email)
    doc = await db["suppression_list"].find_one({"emailHash": h}, {"_id": 1})
    return doc is not None


async def add_suppression(
    email: str,
    reason: str = REASON_MANUAL,
    source: str = "",
    lead_id: str = "",
    keep_email: bool = True,
) -> Optional[dict]:
    """
    Inserisce l'indirizzo nella lista (idempotente).

    keep_email=False omette l'email in chiaro (usato dalla cancellazione GDPR):
    resta solo l'hash, che basta per bloccare gli invii.
    """
    normalized = normalize_email(email)
    if not normalized:
        return None
    h = email_hash(normalized)
    now = utcnow()

    existing = await db["suppression_list"].find_one({"emailHash": h})
    if existing:
        # Non sovrascrive il motivo originale né l'eventuale assenza di email
        return _to_dict(existing)

    doc = {
        "_id": new_id(),
        "emailHash": h,
        "email": normalized if keep_email else None,
        "reason": reason,
        "source": source,
        "leadId": lead_id or None,
        "createdAt": now,
    }
    await db["suppression_list"].insert_one(doc)
    logger.info("[SUPPRESSION] Aggiunto %s (reason=%s source=%s)",
                normalized if keep_email else h[:12], reason, source)
    return _to_dict(doc)


async def remove_suppression(email: str) -> bool:
    """Rimuove l'indirizzo dalla lista (riattiva gli invii marketing)."""
    result = await db["suppression_list"].delete_one({"emailHash": email_hash(email)})
    return result.deleted_count > 0


async def list_suppressions(limit: int = 100, offset: int = 0) -> list[dict]:
    cursor = (
        db["suppression_list"]
        .find({})
        .sort("createdAt", -1)
        .skip(offset)
        .limit(min(limit, 500))
    )
    return [_to_dict(d) async for d in cursor]


def marketing_footer(email: str, source: str = "", enrollment_id: str = "") -> str:
    """
    Footer HTML per le email marketing: blocco legale + link di disiscrizione.

    Il blocco legale (ragione sociale, sede, P.IVA se configurata) è richiesto
    dal controllo pre-invio F4 e dalle comunicazioni commerciali.
    """
    url = build_unsubscribe_url(email, source=source, enrollment_id=enrollment_id)
    lines = [settings.COMPANY_NAME]
    if settings.COMPANY_ADDRESS:
        lines.append(settings.COMPANY_ADDRESS)
    if settings.COMPANY_VAT_ID:
        lines.append(f"P.IVA {settings.COMPANY_VAT_ID}")
    company_block = "<br>".join(lines)
    return (
        '<br><hr style="border:none;border-top:1px solid #ddd;margin:24px 0">'
        '<p style="font-size:12px;color:#666">'
        "Ricevi questa email perché hai chiesto informazioni su AiChain Solutions.<br>"
        f'<a href="{url}" style="color:#666">Non vuoi più ricevere email di questo tipo? Disiscriviti</a>'
        "</p>"
        f'<p style="font-size:11px;color:#999">{company_block}</p>'
    )
