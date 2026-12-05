from typing import Optional
from datetime import date as date_type, datetime, time as time_type
from app.schemas.booking import BookingCreate
from app.services.db_service import db, get_document, utcnow, new_id
from pymongo import ASCENDING

# Fasce orarie del form di prenotazione (ore sul tempo memorizzato nello slot)
TIME_BANDS = {
    "morning": (time_type(9, 0), time_type(12, 0)),
    "afternoon": (time_type(14, 0), time_type(18, 0)),
}


async def find_available_slot(preferred_date: date_type, preferred_time: str) -> Optional[dict]:
    """
    Primo slot libero nella data e fascia richiesta dal form pubblico (P18).

    preferred_date: data del calendario; preferred_time: "morning" | "afternoon".
    """
    band = TIME_BANDS.get(preferred_time)
    if not band:
        return None
    start = datetime.combine(preferred_date, band[0])
    end = datetime.combine(preferred_date, band[1])
    doc = await db["booking_slots"].find_one(
        {"isAvailable": True, "startTime": {"$gte": start, "$lt": end}},
        sort=[("startTime", ASCENDING)],
    )
    if not doc:
        return None
    doc = dict(doc)
    doc["id"] = doc.pop("_id")
    return doc


async def list_available_slots() -> list[dict]:
    cursor = db["booking_slots"].find({"isAvailable": True}).sort("startTime", ASCENDING)
    results = []
    async for doc in cursor:
        doc = dict(doc)
        doc["id"] = doc.pop("_id")
        results.append(doc)
    return results


async def get_slot(slot_id: str) -> Optional[dict]:
    doc = await db["booking_slots"].find_one({"_id": slot_id})
    if not doc:
        return None
    doc = dict(doc)
    doc["id"] = doc.pop("_id")
    return doc


async def create_booking(data: BookingCreate, lead_id: str = None) -> dict:
    booking_id = new_id()
    now = utcnow()

    # Claim atomico dello slot: evita double-booking su richieste concorrenti
    slot = await db["booking_slots"].find_one_and_update(
        {"_id": data.slotId, "isAvailable": True},
        {"$set": {
            "isAvailable": False,
            "bookedBy": data.email,
            "bookingId": booking_id,
            "updatedAt": now,
        }},
    )
    if not slot:
        raise ValueError("Slot non disponibile")

    payload = {
        "_id": booking_id,
        **data.model_dump(exclude={"consent_given", "consent_text"}),
        "leadId": lead_id,
        "status": "confirmed",
        "createdAt": now,
        "updatedAt": now,
        "deletedAt": None,
    }
    await db["bookings"].insert_one(payload)
    doc = dict(payload)
    doc["id"] = doc.pop("_id")
    return doc


async def get_booking(booking_id: str) -> Optional[dict]:
    return await get_document("bookings", booking_id)


async def cancel_booking(booking_id: str) -> Optional[dict]:
    booking = await get_document("bookings", booking_id)
    if not booking:
        return None

    now = utcnow()
    await db["bookings"].update_one(
        {"_id": booking_id},
        {"$set": {"status": "cancelled", "cancelledAt": now, "updatedAt": now}},
    )
    slot_id = booking.get("slotId")
    if slot_id:
        await db["booking_slots"].update_one(
            {"_id": slot_id},
            {"$set": {"isAvailable": True, "bookedBy": None, "bookingId": None, "updatedAt": now}},
        )
    return await get_document("bookings", booking_id)
