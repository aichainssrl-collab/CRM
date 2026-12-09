"""
F16 — Appuntamenti: CRUD e stati.

Un appuntamento è legato a un lead o un deal, ha un intervallo di tempo,
un referente (`assignedTo`) e uno stato:
scheduled → completed | no_show | cancelled. Soft delete con `deletedAt`.
"""
import logging
from datetime import timezone
from typing import Optional

from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.services.db_service import db, new_id, utcnow, _to_dict

logger = logging.getLogger(__name__)

STATUS_SCHEDULED = "scheduled"
STATUS_COMPLETED = "completed"
STATUS_NO_SHOW = "no_show"
STATUS_CANCELLED = "cancelled"


def _as_aware(dt):
    """Mongo restituisce datetime naive (UTC): normalizza per i confronti."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


async def create_appointment(data: AppointmentCreate, created_by: str) -> dict:
    now = utcnow()
    doc = {
        "_id": new_id(),
        **data.model_dump(),
        "status": STATUS_SCHEDULED,
        "createdBy": created_by,
        "createdAt": now,
        "updatedAt": now,
        "completedAt": None,
        "cancelledAt": None,
        "deletedAt": None,
    }
    await db["appointments"].insert_one(doc)
    await _log_activity(doc, f"Appuntamento creato: {doc['title']}")
    return _to_dict(doc)


async def list_appointments(
    start,
    end,
    assigned_to: Optional[str] = None,
    status: Optional[str] = None,
    lead_id: Optional[str] = None,
    limit: int = 200,
) -> list[dict]:
    query: dict = {
        "deletedAt": None,
        "startTime": {"$gte": start, "$lt": end},
    }
    if assigned_to:
        query["assignedTo"] = assigned_to
    if status:
        query["status"] = status
    if lead_id:
        query["leadId"] = lead_id
    cursor = db["appointments"].find(query).sort("startTime", 1).limit(min(limit, 500))
    return [_to_dict(d) async for d in cursor]


async def get_appointment(appointment_id: str) -> Optional[dict]:
    doc = await db["appointments"].find_one({"_id": appointment_id, "deletedAt": None})
    return _to_dict(doc) if doc else None


async def update_appointment(appointment_id: str, data: AppointmentUpdate) -> Optional[dict]:
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        return await get_appointment(appointment_id)

    current = await db["appointments"].find_one({"_id": appointment_id, "deletedAt": None})
    if not current:
        return None
    start = _as_aware(fields.get("startTime", current.get("startTime")))
    end = _as_aware(fields.get("endTime", current.get("endTime")))
    if start and end and end <= start:
        raise ValueError("endTime deve essere successivo a startTime")

    fields["updatedAt"] = utcnow()
    doc = await db["appointments"].find_one_and_update(
        {"_id": appointment_id, "deletedAt": None},
        {"$set": fields},
        return_document=True,
    )
    if doc:
        await _log_activity(doc, f"Appuntamento aggiornato: {doc.get('title')}")
    return _to_dict(doc) if doc else None


async def cancel_appointment(appointment_id: str) -> Optional[dict]:
    """Annulla: ammesso solo da scheduled (o ripetuto su già cancelled = no-op)."""
    now = utcnow()
    doc = await db["appointments"].find_one({"_id": appointment_id, "deletedAt": None})
    if not doc:
        return None
    if doc.get("status") == STATUS_CANCELLED:
        return _to_dict(doc)
    if doc.get("status") != STATUS_SCHEDULED:
        raise ValueError(f"Impossibile annullare un appuntamento {doc.get('status')}")

    updated = await db["appointments"].find_one_and_update(
        {"_id": appointment_id, "status": STATUS_SCHEDULED, "deletedAt": None},
        {"$set": {
            "status": STATUS_CANCELLED,
            "cancelledAt": now,
            "updatedAt": now,
        }},
        return_document=True,
    )
    if updated:
        await _log_activity(updated, f"Appuntamento annullato: {updated.get('title')}")
    return _to_dict(updated) if updated else None


async def complete_appointment(appointment_id: str, *, no_show: bool = False) -> Optional[dict]:
    """Concludi come effettuato (o no_show). Ammesso solo da scheduled."""
    now = utcnow()
    doc = await db["appointments"].find_one({"_id": appointment_id, "deletedAt": None})
    if not doc:
        return None
    if doc.get("status") != STATUS_SCHEDULED:
        raise ValueError(f"Impossibile concludere un appuntamento {doc.get('status')}")

    updated = await db["appointments"].find_one_and_update(
        {"_id": appointment_id, "status": STATUS_SCHEDULED, "deletedAt": None},
        {"$set": {
            "status": STATUS_NO_SHOW if no_show else STATUS_COMPLETED,
            "completedAt": now,
            "updatedAt": now,
        }},
        return_document=True,
    )
    if updated:
        label = "mancata partecipazione" if no_show else "concluso"
        await _log_activity(updated, f"Appuntamento {label}: {updated.get('title')}")
    return _to_dict(updated) if updated else None


async def _log_activity(doc: dict, description: str) -> None:
    lead_id = doc.get("leadId")
    if not lead_id:
        return
    try:
        from app.services.activity_service import append_activity
        await append_activity(lead_id, {
            "type": "appointment",
            "description": description,
            "userId": doc.get("createdBy") or "system",
        })
    except Exception:
        logger.exception("activity log appuntamento fallita")
