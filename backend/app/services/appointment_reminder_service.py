"""
F16 — Promemoria appuntamenti via email.

Invia un promemoria al referente (`assignedTo`) quando manca
`reminderMinutesBefore` minuti all'inizio (default 30). Anti-duplicato:
un solo promemoria per appuntamento (bucket "upcoming"), finché non viene
ripianificato o annullato. Collezione: appointment_reminders.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.services.db_service import db, new_id, utcnow

logger = logging.getLogger(__name__)

BUCKET_UPCOMING = "upcoming"


def _aware(dt: Any) -> Optional[datetime]:
    if isinstance(dt, datetime):
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


async def _user_email(uid: str) -> Optional[str]:
    if not uid:
        return None
    doc = await db["users"].find_one({"_id": uid})
    return (doc or {}).get("email")


async def _already_reminded(appointment_id: str) -> bool:
    doc = await db["appointment_reminders"].find_one({
        "appointmentId": appointment_id,
        "bucket": BUCKET_UPCOMING,
        "deletedAt": None,
    })
    return bool(doc)


async def _mark_reminded(appointment_id: str, to: str, email_id: Optional[str]) -> None:
    await db["appointment_reminders"].insert_one({
        "_id": new_id(),
        "appointmentId": appointment_id,
        "bucket": BUCKET_UPCOMING,
        "to": to,
        "emailId": email_id,
        "createdAt": utcnow(),
        "deletedAt": None,
    })


def _reminder_html(title: str, start: Optional[datetime], meeting_type: str, location: Optional[str]) -> str:
    when = start.strftime("%d/%m/%Y %H:%M") if start else "—"
    where = location or "—"
    return f"""
    <div style="font-family:Arial,sans-serif;max-width:560px">
      <h2 style="margin:0 0 12px">Promemoria appuntamento: {title}</h2>
      <p>Sta per iniziare un appuntamento.</p>
      <ul>
        <li><strong>Inizio:</strong> {when}</li>
        <li><strong>Tipo:</strong> {meeting_type or "—"}</li>
        <li><strong>Dove:</strong> {where}</li>
      </ul>
      <p style="color:#666;font-size:12px">Promemoria automatico AiChain CRM</p>
    </div>
    """


async def send_due_appointment_reminders(
    *,
    now: Optional[datetime] = None,
    force: bool = False,
    only_uid: Optional[str] = None,
) -> dict:
    """
    Invia i promemoria dovuti. Ritorna {sent, skipped, errors, items[]}.
    """
    from app.services.email_service import send_email_ex

    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    query: dict[str, Any] = {
        "deletedAt": None,
        "status": "scheduled",
        "startTime": {"$gt": now},
    }
    if only_uid:
        query["assignedTo"] = only_uid

    sent = skipped = errors = 0
    items: list[dict] = []

    async for appt in db["appointments"].find(query).sort("startTime", 1).limit(200):
        start = _aware(appt.get("startTime"))
        if not start:
            continue
        minutes = appt.get("reminderMinutesBefore")
        minutes = minutes if isinstance(minutes, int) and minutes >= 0 else 30
        remind_at = start - timedelta(minutes=minutes)
        if remind_at > now:
            continue

        appt_id = appt["_id"]
        if not force and await _already_reminded(appt_id):
            skipped += 1
            items.append({"appointmentId": appt_id, "title": appt.get("title"), "status": "skipped"})
            continue

        to = await _user_email(appt.get("assignedTo") or "")
        if not to:
            from app.config import settings
            to = settings.EMAIL_FROM
        if not to:
            errors += 1
            items.append({"appointmentId": appt_id, "title": appt.get("title"), "status": "no_email"})
            continue

        try:
            result = await send_email_ex(
                to=to,
                subject=f"[CRM] Promemoria appuntamento: {appt.get('title')}",
                html=_reminder_html(
                    appt.get("title") or "Appuntamento",
                    start,
                    appt.get("meetingType") or "",
                    appt.get("location"),
                ),
                category="service",
            )
            if result.get("ok"):
                sent += 1
                await _mark_reminded(appt_id, to, result.get("id"))
                items.append({
                    "appointmentId": appt_id,
                    "title": appt.get("title"),
                    "status": "sent",
                    "to": to,
                    "mock": result.get("mock"),
                })
            else:
                errors += 1
                items.append({
                    "appointmentId": appt_id,
                    "title": appt.get("title"),
                    "status": "error",
                    "error": result.get("error"),
                })
        except Exception as exc:
            logger.exception("appointment reminder failed")
            errors += 1
            items.append({
                "appointmentId": appt_id,
                "title": appt.get("title"),
                "status": "error",
                "error": str(exc),
            })

    return {
        "sent": sent,
        "skipped": skipped,
        "errors": errors,
        "items": items,
        "timestamp": now.isoformat(),
    }


async def list_recent_reminders(limit: int = 50) -> list[dict]:
    cursor = db["appointment_reminders"].find({"deletedAt": None}).sort("createdAt", -1).limit(min(limit, 200))
    return [
        {
            "id": d["_id"],
            "appointmentId": d.get("appointmentId"),
            "bucket": d.get("bucket"),
            "to": d.get("to"),
            "emailId": d.get("emailId"),
            "createdAt": d.get("createdAt").isoformat() if hasattr(d.get("createdAt"), "isoformat") else None,
        }
        async for d in cursor
    ]
