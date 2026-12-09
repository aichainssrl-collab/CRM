"""
F2 — Gestione rimbalzi e reclami Resend.

- `email.bounced` (Permanent) → email marcata invalida, suppression list,
  iscrizioni alle sequenze fermate. I rimbalzi temporanei non sopprimono.
- `email.complained` → opt-out immediato (suppression list) + notifica admin.
- Bounce rate oltre la soglia → sospensione degli invii marketing + notifica.

I webhook Resend sono firmati (Svix): senza `RESEND_WEBHOOK_SECRET` o senza
firma valida niente viene accettato (fail closed, come per WhatsApp P6).
"""
import base64
import hashlib
import hmac
import json
import logging
import time
from datetime import timedelta
from typing import Any, Optional

from app.config import settings
from app.services.db_service import db, new_id, utcnow
from app.services.suppression_service import (
    add_suppression,
    normalize_email,
    REASON_BOUNCE,
    REASON_COMPLAINT,
)

logger = logging.getLogger(__name__)

# Firma Svix: la timestamp deve essere recente (anti-replay)
SIGNATURE_TOLERANCE_SECONDS = 300

SUSPENSION_FLAG_ID = "marketing_suspension"
RATE_WINDOW_DAYS = 7


# ── Verifica firma (Svix) ─────────────────────────────────────────────────────

def verify_resend_signature(raw_body: bytes, headers, secret: str) -> bool:
    """
    True se gli header Svix sono la firma valida del corpo esatto.

    Schema manuale Svix: HMAC-SHA256 su `{svix-id}.{svix-timestamp}.{payload}`
    con la chiave decodata dal secret (`whsec_<base64>`), confronto timing-safe.
    """
    if not secret:
        return False
    svix_id = headers.get("svix-id", "") if headers else ""
    svix_ts = headers.get("svix-timestamp", "") if headers else ""
    svix_sig = headers.get("svix-signature", "") if headers else ""
    if not svix_id or not svix_ts or not svix_sig:
        return False

    try:
        ts = int(svix_ts)
    except (TypeError, ValueError):
        return False
    if abs(time.time() - ts) > SIGNATURE_TOLERANCE_SECONDS:
        return False

    try:
        key_b64 = secret.split("whsec_", 1)[1] if secret.startswith("whsec_") else secret
        key = base64.b64decode(key_b64)
    except Exception:
        return False

    signed = f"{svix_id}.{svix_ts}.{raw_body.decode('utf-8')}".encode("utf-8")
    expected = base64.b64encode(
        hmac.new(key, signed, hashlib.sha256).digest()
    ).decode("ascii")

    for part in svix_sig.split(" "):
        if part.startswith("v1,") and hmac.compare_digest(part[3:], expected):
            return True
    return False


# ── Sospensione invii marketing ──────────────────────────────────────────────

async def is_marketing_suspended() -> bool:
    doc = await db["system_flags"].find_one({"_id": SUSPENSION_FLAG_ID})
    return bool(doc and doc.get("active"))


async def resume_marketing(user_id: str) -> bool:
    """Riattiva gli invii marketing (solo admin, via API)."""
    await db["system_flags"].update_one(
        {"_id": SUSPENSION_FLAG_ID},
        {"$set": {
            "active": False,
            "resumedBy": user_id,
            "resumedAt": utcnow(),
            "updatedAt": utcnow(),
        }},
        upsert=True,
    )
    logger.info("[BOUNCE] Invii marketing riattivati da %s", user_id)
    return True


async def check_bounce_rate() -> dict:
    """
    Calcola il bounce rate degli ultimi giorni e sospende gli invii marketing
    se supera la soglia (F2: > 3%).

    Per evitare falsi allarmi a volumi bassi la soglia si applica solo oltre
    `BOUNCE_RATE_MIN_SAMPLE` esiti complessivi.
    """
    since = utcnow() - timedelta(days=RATE_WINDOW_DAYS)
    window = {"createdAt": {"$gte": since}}
    bounced = await db["email_events"].count_documents({**window, "type": "email.bounced"})
    delivered = await db["email_events"].count_documents({**window, "type": "email.delivered"})
    total = bounced + delivered
    rate = round(bounced / total * 100, 1) if total else 0.0

    suspended_now = False
    if total >= settings.BOUNCE_RATE_MIN_SAMPLE and rate > settings.BOUNCE_RATE_THRESHOLD:
        already = await is_marketing_suspended()
        await db["system_flags"].update_one(
            {"_id": SUSPENSION_FLAG_ID},
            {"$set": {
                "active": True,
                "reason": f"bounce rate {rate}% > {settings.BOUNCE_RATE_THRESHOLD}%",
                "updatedAt": utcnow(),
            }},
            upsert=True,
        )
        suspended_now = True
        if not already:
            await _notify_admins(
                "Invii marketing sospesi",
                f"Bounce rate {rate}% oltre la soglia {settings.BOUNCE_RATE_THRESHOLD}%: "
                "tutti gli invii marketing sono bloccati fino a nuova decisione.",
                kind="error",
            )

    return {
        "rate": rate,
        "total": total,
        "bounced": bounced,
        "suspended": suspended_now or await is_marketing_suspended(),
    }


# ── Eventi Resend ─────────────────────────────────────────────────────────────

async def handle_resend_event(payload: dict) -> dict:
    """Registra e gestisce un evento webhook Resend."""
    etype = payload.get("type") or ""
    data = payload.get("data") or {}
    recipients = data.get("to") or []
    if isinstance(recipients, str):
        recipients = [recipients]

    # Per le risposte in arrivo conta il mittente, non il nostro indirizzo.
    log_email = data.get("from") if etype == "email.received" else (recipients[0] if recipients else None)
    await db["email_events"].insert_one({
        "_id": new_id(),
        "type": etype,
        "email": normalize_email(log_email) if log_email else None,
        "emailId": data.get("email_id"),
        "bounceType": (data.get("bounce") or {}).get("type"),
        "createdAt": utcnow(),
    })

    handled = []
    if etype == "email.received":
        # F15: una risposta in arrivo — classificata e gestita da reply_service.
        from app.services import reply_service
        result = await reply_service.handle_inbound(data)
        if result.get("fromEmail"):
            handled.append(result["fromEmail"])
    else:
        for raw_email in recipients:
            email = normalize_email(raw_email)
            if not email:
                continue
            if etype == "email.bounced":
                await _handle_bounce(email, data)
                handled.append(email)
            elif etype == "email.complained":
                await _handle_complaint(email, data)
                handled.append(email)

    rate = await check_bounce_rate()
    return {
        "ok": True,
        "type": etype,
        "handled": handled,
        "rate": rate["rate"],
        "suspended": rate["suspended"],
    }


async def _handle_bounce(email: str, data: dict) -> None:
    bounce = data.get("bounce") or {}
    permanent = (bounce.get("type") or "").lower() == "permanent"
    status = "invalid" if permanent else "soft_bounced"

    await db["leads"].update_many(
        {"email": email},
        {"$set": {"emailStatus": status, "updatedAt": utcnow()}},
    )
    if permanent:
        # Rimbalzo permanente: niente piu invii marketing a questo indirizzo.
        # Le iscrizioni vengono messe in pausa: a sbloccarle sara la suppression.
        await add_suppression(email, reason=REASON_BOUNCE, source="resend:bounce")
        await _stop_enrollments(email, final=False)
        logger.info("[BOUNCE] Rimbalzo permanente per %s: suppression + invii annullati", email)
    else:
        await _stop_enrollments(email, final=False)
        logger.info("[BOUNCE] Rimbalzo temporaneo per %s: invii in coda sospesi", email)


async def _handle_complaint(email: str, data: dict) -> None:
    # F2: reclamo = opt-out immediato + notifica
    await add_suppression(email, reason=REASON_COMPLAINT, source="resend:complaint")
    await db["leads"].update_many(
        {"email": email},
        {"$set": {"emailStatus": "complained", "updatedAt": utcnow()}},
    )
    await _stop_enrollments(email, final=True)
    await _notify_admins(
        "Reclamo spam ricevuto",
        f"{email} ha segnalato una nostra email come spam: opt-out immediato applicato.",
        kind="error",
    )
    logger.info("[BOUNCE] Reclamo da %s: suppression + notifica", email)


# ── Helper ────────────────────────────────────────────────────────────────────

async def _stop_enrollments(email: str, final: bool) -> list[dict]:
    """Ferma le iscrizioni attive dell'indirizzo: pausa, oppure opt-out definitivo."""
    target = "unsubscribed" if final else "paused"
    now = utcnow()
    stopped: list[dict] = []
    async for seq in db["email_sequences"].find({"deletedAt": None}):
        enrollments = seq.get("enrollments") or []
        changed = False
        for enr in enrollments:
            if normalize_email(enr.get("leadEmail") or "") != email:
                continue
            if enr.get("status") in ("active", "paused"):
                enr["status"] = target
                enr["completedAt"] = now if final else enr.get("completedAt")
                enr["nextSendAt"] = None
                changed = True
                stopped.append({"sequenceId": seq["_id"], "enrollmentId": enr.get("id")})
        if changed:
            await db["email_sequences"].update_one(
                {"_id": seq["_id"]}, {"$set": {"enrollments": enrollments}},
            )
    return stopped


async def _notify_admins(title: str, body: str, kind: str = "warning") -> None:
    from app.services.notification_service import create_notification
    async for user in db["users"].find({"role": "admin", "isActive": True}, {"_id": 1}):
        try:
            await create_notification(user["_id"], title, body, kind=kind)
        except Exception:
            logger.exception("notifica admin fallita")
