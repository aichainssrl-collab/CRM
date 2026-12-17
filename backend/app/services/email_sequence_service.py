"""
Email sequence service — business logic for drip campaigns.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional
from app.services.db_service import db, new_id, utcnow, _to_dict
from app.services.email_service import send_email, CATEGORY_MARKETING
from app.services.suppression_service import (
    add_suppression,
    is_suppressed,
    marketing_footer,
    REASON_UNSUBSCRIBED,
)
from app.config import settings
import logging

logger = logging.getLogger(__name__)

# Dopo un invio fallito si riprova lo stesso step; esauriti i tentativi
# l'iscrizione va in pausa. La chiave di idempotenza Resend evita i doppi invii
# dopo un timeout, ma vale 24 ore: process_due_enrollments va eseguito
# regolarmente (almeno ogni ora) perché i tentativi restino in quella finestra.
MAX_SEND_ATTEMPTS = 3
SEND_RETRY_DELAY = timedelta(hours=1)


class EnrollmentConflictError(Exception):
    """Operazione non ammessa per lo stato dell'iscrizione (es. disiscritta)."""


def _as_utc(value: datetime) -> datetime:
    """Motor restituisce date UTC senza fuso orario: lo aggiunge."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _find_enrollment(seq: Optional[dict], enrollment_id: str) -> Optional[dict]:
    enrollments = (seq or {}).get("enrollments") or []
    return next((e for e in enrollments if e["id"] == enrollment_id), None)


def _is_opted_out(seq: dict, lead: dict) -> bool:
    """True se il lead (o la stessa email) si è disiscritto da questa sequenza."""
    email = (lead.get("email") or "").strip().lower()
    for enr in seq.get("enrollments") or []:
        if enr.get("status") != "unsubscribed":
            continue
        if enr.get("leadId") == lead["_id"]:
            return True
        if email and (enr.get("leadEmail") or "").strip().lower() == email:
            return True
    return False


async def _update_enrollment(
    seq_id: str, enrollment_id: str, fields: dict, **expected
) -> Optional[dict]:
    """
    Aggiorna in modo atomico solo i campi indicati, se l'iscrizione corrisponde
    ancora a `expected`. Così non si sovrascrive una disiscrizione concorrente.
    """
    doc = await db["email_sequences"].find_one_and_update(
        {
            "_id": seq_id,
            "deletedAt": None,
            "enrollments": {"$elemMatch": {"id": enrollment_id, **expected}},
        },
        {"$set": {
            **{f"enrollments.$.{key}": value for key, value in fields.items()},
            "updatedAt": utcnow(),
        }},
        return_document=True,
    )
    return _find_enrollment(doc, enrollment_id)


async def create_sequence(data: dict, created_by: str) -> dict:
    """Create a new email sequence with steps."""
    now = utcnow()
    doc = {
        "_id": new_id(),
        "name": data["name"],
        "description": data.get("description", ""),
        "steps": data.get("steps", []),
        "isActive": False,
        # F14: l'invio diretto è una scelta esplicita; di default serve l'approvazione
        "requiresApproval": data.get("requiresApproval", True),
        "enrollments": [],
        "createdBy": created_by,
        "createdAt": now,
        "updatedAt": now,
        "deletedAt": None,
    }
    await db["email_sequences"].insert_one(doc)
    return _to_dict(doc)


async def list_sequences(include_deleted: bool = False) -> list[dict]:
    query = {} if include_deleted else {"deletedAt": None}
    cursor = db["email_sequences"].find(query).sort("createdAt", -1)
    docs = await cursor.to_list(length=100)
    return [_to_dict(d) for d in docs]


async def get_sequence(seq_id: str) -> Optional[dict]:
    doc = await db["email_sequences"].find_one({"_id": seq_id, "deletedAt": None})
    return _to_dict(doc) if doc else None


async def update_sequence(seq_id: str, data: dict) -> Optional[dict]:
    now = utcnow()
    update = {**data, "updatedAt": now}
    doc = await db["email_sequences"].find_one_and_update(
        {"_id": seq_id, "deletedAt": None},
        {"$set": update},
        return_document=True,
    )
    return _to_dict(doc) if doc else None


async def delete_sequence(seq_id: str) -> bool:
    now = utcnow()
    result = await db["email_sequences"].update_one(
        {"_id": seq_id, "deletedAt": None},
        {"$set": {"deletedAt": now, "updatedAt": now}},
    )
    return result.modified_count > 0


async def set_active(seq_id: str, active: bool) -> Optional[dict]:
    return await update_sequence(seq_id, {"isActive": active})


async def enroll_lead(seq_id: str, lead_id: str) -> Optional[dict]:
    """Enroll a lead in a sequence. Starts at step 0."""
    seq = await get_sequence(seq_id)
    if not seq:
        return None

    lead = await db["leads"].find_one({"_id": lead_id, "deletedAt": None})
    if not lead:
        return None

    if _is_opted_out(seq, lead):
        raise EnrollmentConflictError("Il lead si è disiscritto da questa sequenza")

    if await is_suppressed(lead.get("email")):
        raise EnrollmentConflictError("Il lead è nella lista «non contattare»")

    # Evita doppia iscrizione alla stessa sequenza
    existing = seq.get("enrollments") or []
    for enr in existing:
        if enr.get("leadId") == lead_id and enr.get("status") in ("active", "paused"):
            return enr

    now = utcnow()
    steps = seq.get("steps", [])
    first_send = now if steps else None

    enrollment = {
        "id": new_id(),
        "leadId": lead_id,
        "leadEmail": lead.get("email"),
        "leadName": f"{lead.get('firstName') or ''} {lead.get('lastName') or ''}".strip() or lead.get("email"),
        "currentStep": 0,
        "status": "active",  # active | paused | completed | unsubscribed
        "startedAt": now,
        "nextSendAt": first_send,
        "sendAttempts": 0,
        "completedAt": None,
    }

    result = await db["email_sequences"].update_one(
        {
            "_id": seq_id,
            "deletedAt": None,
            "enrollments": {"$not": {"$elemMatch": {
                "leadId": lead_id,
                "status": {"$in": ["active", "paused", "unsubscribed"]},
            }}},
        },
        {"$push": {"enrollments": enrollment}, "$set": {"updatedAt": now}},
    )

    if result.matched_count == 0:
        raise EnrollmentConflictError("L'iscrizione è cambiata nel frattempo: riprova")

    # Primo step subito, se la sequenza è attiva. L'iscrizione è già salvata:
    # in caso di errore ci riprova process_due_enrollments.
    if steps:
        try:
            await _deliver_step(seq_id, enrollment["id"], 0)
        except Exception:
            logger.exception("[SEQUENCE] Primo invio fallito (enrollment=%s)", enrollment["id"])

    return _find_enrollment(await get_sequence(seq_id), enrollment["id"]) or enrollment


async def _deliver_step(seq_id: str, enrollment_id: str, step_index: int) -> str:
    """
    Unico punto di invio degli step. Rilegge lo stato subito prima di inviare,
    così valgono anche pause e disiscrizioni arrivate nel frattempo.

    Ritorna: "sent" (inviato ora) | "done" (niente da inviare) |
             "skipped" (invio non ammesso) | "failed" (da riprovare).
    """
    seq = await get_sequence(seq_id)
    enrollment = _find_enrollment(seq, enrollment_id)
    if (
        not enrollment
        or not seq.get("isActive")
        or enrollment["status"] != "active"
        or enrollment["currentStep"] != step_index
    ):
        return "skipped"

    expected = {"status": "active", "currentStep": step_index}

    if step_index >= len(seq.get("steps", [])):
        return "done"  # step rimosso dalla sequenza dopo l'iscrizione

    lead = await db["leads"].find_one({"_id": enrollment["leadId"], "deletedAt": None})
    if not lead:
        await _update_enrollment(seq_id, enrollment_id, {"status": "paused"}, **expected)
        return "skipped"

    if _is_opted_out(seq, lead):
        await _update_enrollment(
            seq_id, enrollment_id,
            {"status": "unsubscribed", "completedAt": utcnow(), "nextSendAt": None},
            **expected,
        )
        return "skipped"

    if await is_suppressed(lead.get("email")):
        await _update_enrollment(
            seq_id, enrollment_id,
            {"status": "unsubscribed", "completedAt": utcnow(), "nextSendAt": None},
            **expected,
        )
        return "skipped"

    already_sent = await db["email_sends"].find_one({
        "enrollmentId": enrollment_id,
        "stepIndex": step_index,
    })
    if already_sent:
        return "done"

    # F14: outbox con approvazione — l'invio diretto è solo per esplicita scelta
    if seq.get("requiresApproval", True):
        from app.services import email_outbox_service as outbox_service
        await outbox_service.queue_step(seq, enrollment, lead, step_index)
        return "queued"

    if await _send_step(lead, seq, enrollment_id, step_index):
        return "sent"

    attempts = (enrollment.get("sendAttempts") or 0) + 1
    fields = {"sendAttempts": attempts, "nextSendAt": utcnow() + SEND_RETRY_DELAY}
    if attempts >= MAX_SEND_ATTEMPTS:
        fields["status"] = "paused"
    logger.warning(
        "[SEQUENCE] Invio fallito (enrollment=%s step=%s tentativo=%s/%s)",
        enrollment_id, step_index, attempts, MAX_SEND_ATTEMPTS,
    )
    await _update_enrollment(seq_id, enrollment_id, fields, **expected)
    return "failed"


async def _send_step(lead: dict, sequence: dict, enrollment_id: str, step_index: int) -> bool:
    """Send a single step email to a lead."""
    # CRM-09: blocca invii a email segnaposto
    email = (lead.get("email") or "").lower()
    if "@placeholder" in email or email.endswith(".invalid"):
        logger.warning("[SEQUENCE] Skip invio a email segnaposto: %s", email)
        return False
    steps = sequence.get("steps", [])
    if step_index >= len(steps):
        return False

    step = steps[step_index]
    subject = step.get("subject", "AiChain Solutions")
    body_html = step.get("bodyHtml", "<p>Ciao!</p>")

    # Personalize
    first_name = lead.get("firstName") or ""
    body_html = body_html.replace("{firstName}", first_name)
    body_html = body_html.replace("{company}", lead.get("companyName") or "")
    subject = subject.replace("{firstName}", first_name)
    body_html += marketing_footer(
        lead["email"],
        source=f"sequence:{sequence['id']}",
        enrollment_id=enrollment_id,
    )

    email_id = await send_email(
        to=lead["email"],
        subject=subject,
        html=body_html,
        idempotency_key=f"sequence/{enrollment_id}/{step_index}",
        category=CATEGORY_MARKETING,
    )

    if email_id:
        logger.info(f"[SEQUENCE] Sent step {step_index} of '{sequence['name']}' to {lead['email']} (email_id={email_id})")

        # Log the send
        await db["email_sends"].insert_one({
            "_id": new_id(),
            "sequenceId": sequence["id"],
            "enrollmentId": enrollment_id,
            "leadId": lead["_id"],
            "stepIndex": step_index,
            "emailId": email_id,
            "subject": subject,
            "sentAt": utcnow(),
        })

    return email_id is not None


async def advance_enrollment(
    seq_id: str, enrollment_id: str, from_step: Optional[int] = None
) -> Optional[dict]:
    """
    Advance an enrollment to the next step.

    from_step: se indicato, avanza solo se l'iscrizione è ancora a quello step.
    """
    seq = await get_sequence(seq_id)
    enrollment = _find_enrollment(seq, enrollment_id)
    if not enrollment or enrollment["status"] != "active":
        return None

    current_step = enrollment["currentStep"]
    if from_step is not None and current_step != from_step:
        return None

    steps = seq.get("steps", [])
    next_step = current_step + 1
    delay_days = None

    if next_step >= len(steps):
        # Sequence complete
        fields = {"status": "completed", "completedAt": utcnow(), "nextSendAt": None}
    else:
        # Calculate next send time from step delay
        delay_days = steps[next_step].get("delayDays", 3)
        fields = {
            "currentStep": next_step,
            "nextSendAt": utcnow() + timedelta(days=delay_days),
            "sendAttempts": 0,
        }

    updated = await _update_enrollment(
        seq_id, enrollment_id, fields, status="active", currentStep=current_step
    )
    if updated and delay_days == 0:
        # Send immediately if delay is 0
        await _deliver_step(seq_id, enrollment_id, next_step)
        updated = _find_enrollment(await get_sequence(seq_id), enrollment_id)

    return updated


async def pause_enrollment(seq_id: str, enrollment_id: str) -> Optional[dict]:
    return await _set_enrollment_status(
        seq_id, enrollment_id, {"status": "paused"}, allowed_from=["active", "paused"]
    )


async def resume_enrollment(seq_id: str, enrollment_id: str) -> Optional[dict]:
    return await _set_enrollment_status(
        seq_id, enrollment_id, {"status": "active", "sendAttempts": 0},
        allowed_from=["active", "paused"],
    )


async def unsubscribe_enrollment(seq_id: str, enrollment_id: str) -> Optional[dict]:
    updated = await _set_enrollment_status(
        seq_id, enrollment_id,
        {"status": "unsubscribed", "completedAt": utcnow(), "nextSendAt": None},
    )
    if updated:
        # La disiscrizione vale per tutti gli invii marketing (F1), non solo
        # per questa sequenza.
        email = updated.get("leadEmail")
        if email:
            await add_suppression(
                email,
                reason=REASON_UNSUBSCRIBED,
                source=f"sequence:{seq_id}",
                lead_id=updated.get("leadId") or "",
            )
    return updated


async def _set_enrollment_status(
    seq_id: str,
    enrollment_id: str,
    fields: dict,
    allowed_from: Optional[list[str]] = None,
) -> Optional[dict]:
    expected = {"status": {"$in": allowed_from}} if allowed_from else {}
    updated = await _update_enrollment(seq_id, enrollment_id, fields, **expected)
    if updated:
        return updated

    current = _find_enrollment(await get_sequence(seq_id), enrollment_id)
    if not current:
        return None
    raise EnrollmentConflictError(
        f"Operazione non consentita: lo stato dell'iscrizione è «{current['status']}»"
    )


async def process_due_enrollments() -> int:
    """
    Process enrollments whose nextSendAt is due. Call from cron/handler.

    Ritorna il numero di step scaduti inviati.
    """
    now = utcnow()
    processed = 0

    cursor = db["email_sequences"].find({"isActive": True, "deletedAt": None})
    async for seq in cursor:
        seq_id = seq["_id"]
        for enrollment in seq.get("enrollments", []):
            if enrollment["status"] != "active":
                continue
            next_send = enrollment.get("nextSendAt")
            if not next_send or _as_utc(next_send) > now:
                continue

            step_index = enrollment["currentStep"]
            try:
                outcome = await _deliver_step(seq_id, enrollment["id"], step_index)
                if outcome == "sent":
                    processed += 1
                if outcome in ("sent", "done"):
                    await advance_enrollment(seq_id, enrollment["id"], from_step=step_index)
            except Exception:
                # Un errore su un'iscrizione non deve bloccare le altre
                logger.exception("[SEQUENCE] Errore (enrollment=%s)", enrollment["id"])

    return processed


async def get_sequence_stats(seq_id: str) -> dict:
    """Get enrollment statistics for a sequence."""
    seq = await get_sequence(seq_id)
    if not seq:
        return {}

    enrollments = seq.get("enrollments", [])
    total = len(enrollments)
    active = sum(1 for e in enrollments if e["status"] == "active")
    completed = sum(1 for e in enrollments if e["status"] == "completed")
    paused = sum(1 for e in enrollments if e["status"] == "paused")
    unsubscribed = sum(1 for e in enrollments if e["status"] == "unsubscribed")

    return {
        "total": total,
        "active": active,
        "completed": completed,
        "paused": paused,
        "unsubscribed": unsubscribed,
        "completionRate": round(completed / total * 100, 1) if total > 0 else 0,
    }