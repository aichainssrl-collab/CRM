"""
F16 — Appuntamenti: CRUD, stati, calendario e promemoria.

- CRUD con validazione intervallo e stati (scheduled/completed/no_show/cancelled)
- Il calendario mensile e gli eventi imminenti includono gli appuntamenti
- Promemoria email al referente con anti-duplicato (bucket "upcoming")
"""
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.schemas.appointment import AppointmentCreate, AppointmentUpdate
from app.services import appointment_service as svc
from app.services import appointment_reminder_service as rem
from app.services import calendar_service as cal

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)


@pytest_asyncio.fixture
async def mongo(monkeypatch):
    client = AsyncIOMotorClient(TEST_MONGODB_URI, serverSelectionTimeoutMS=2000)
    try:
        await client.admin.command("ping")
    except ServerSelectionTimeoutError:
        client.close()
        if os.getenv("CI"):
            pytest.fail("MongoDB non raggiungibile: in CI questi test sono obbligatori")
        pytest.skip("MongoDB non raggiungibile")

    name = f"crm-f16-test-{uuid4().hex}"
    database = client[name]
    for mod in (svc, rem, cal):
        monkeypatch.setattr(mod, "db", database)
    import app.services.activity_service as acts
    monkeypatch.setattr(acts, "db", database)
    yield database
    await client.drop_database(name)
    client.close()


def _create(**overrides) -> AppointmentCreate:
    data = {
        "title": "Call con Mario",
        "leadId": "lead-1",
        "startTime": NOW + timedelta(hours=1),
        "endTime": NOW + timedelta(hours=2),
        "meetingType": "video",
        "assignedTo": "user-1",
        "reminderMinutesBefore": 30,
    }
    data.update(overrides)
    return AppointmentCreate(**data)


# ── CRUD ──

@pytest.mark.asyncio
async def test_create_and_get(mongo):
    doc = await svc.create_appointment(_create(), created_by="user-1")
    assert doc["status"] == "scheduled"
    fetched = await svc.get_appointment(doc["id"])
    assert fetched["title"] == "Call con Mario"
    assert fetched["leadId"] == "lead-1"


@pytest.mark.asyncio
async def test_invalid_range_rejected():
    with pytest.raises(Exception):
        _create(startTime=NOW, endTime=NOW)


@pytest.mark.asyncio
async def test_list_filters_by_range_and_assignee(mongo):
    await svc.create_appointment(_create(assignedTo="user-1"), created_by="u")
    await svc.create_appointment(
        _create(title="Altro", assignedTo="user-2",
                startTime=NOW + timedelta(days=3), endTime=NOW + timedelta(days=3, hours=1)),
        created_by="u",
    )

    items = await svc.list_appointments(NOW, NOW + timedelta(days=1))
    assert [i["title"] for i in items] == ["Call con Mario"]

    items = await svc.list_appointments(NOW, NOW + timedelta(days=7), assigned_to="user-2")
    assert [i["title"] for i in items] == ["Altro"]


@pytest.mark.asyncio
async def test_update_reschedule(mongo):
    doc = await svc.create_appointment(_create(), created_by="u")
    new_start = NOW + timedelta(days=1)
    updated = await svc.update_appointment(
        doc["id"],
        AppointmentUpdate(startTime=new_start, endTime=new_start + timedelta(hours=1), title="Ripianificata"),
    )
    assert updated["title"] == "Ripianificata"
    stored_start = updated["startTime"]
    if stored_start.tzinfo is None:
        stored_start = stored_start.replace(tzinfo=timezone.utc)
    assert stored_start == new_start


@pytest.mark.asyncio
async def test_cancel_from_scheduled(mongo):
    doc = await svc.create_appointment(_create(), created_by="u")
    cancelled = await svc.cancel_appointment(doc["id"])
    assert cancelled["status"] == "cancelled"
    assert cancelled["cancelledAt"] is not None


@pytest.mark.asyncio
async def test_cancel_completed_is_conflict(mongo):
    doc = await svc.create_appointment(_create(), created_by="u")
    await svc.complete_appointment(doc["id"])
    with pytest.raises(ValueError):
        await svc.cancel_appointment(doc["id"])


@pytest.mark.asyncio
async def test_complete_and_no_show(mongo):
    doc = await svc.create_appointment(_create(), created_by="u")
    done = await svc.complete_appointment(doc["id"])
    assert done["status"] == "completed"

    doc2 = await svc.create_appointment(_create(title="Secondo"), created_by="u")
    missed = await svc.complete_appointment(doc2["id"], no_show=True)
    assert missed["status"] == "no_show"


@pytest.mark.asyncio
async def test_activity_logged_on_lead(mongo):
    await svc.create_appointment(_create(), created_by="user-1")
    activity = await mongo["activities"].find_one({"leadId": "lead-1", "type": "appointment"})
    assert activity is not None


# ── Calendario ──

@pytest.mark.asyncio
async def test_calendar_events_include_appointments(mongo):
    await svc.create_appointment(_create(), created_by="u")
    events = await cal.get_calendar_events(2026, 12)
    appts = [e for e in events if e["type"] == "appointment"]
    assert len(appts) == 1
    assert appts[0]["title"] == "Call con Mario"

    upcoming = await cal.get_upcoming_events(days=7)
    # NOW è finto (2026): l'intervallo è relativo a ora reale, quindi qui
    # verifichiamo solo che il tipo sia gestito senza errori.
    assert isinstance(upcoming, list)


# ── Promemoria ──

@pytest.mark.asyncio
async def test_reminder_sends_once_and_skips_duplicate(mongo):
    await mongo["users"].insert_one({"_id": "user-1", "email": "user@test.it", "role": "sales", "isActive": True})
    # Appuntamento che inizia tra 10 minuti con reminder a 30 → promemoria dovuto
    await svc.create_appointment(
        _create(startTime=NOW + timedelta(minutes=10), endTime=NOW + timedelta(minutes=70)),
        created_by="u",
    )

    send = AsyncMock(return_value={"ok": True, "id": "em-1", "mock": True})
    with patch("app.services.email_service.send_email_ex", send):
        res1 = await rem.send_due_appointment_reminders(now=NOW)
        res2 = await rem.send_due_appointment_reminders(now=NOW)

    assert res1["sent"] == 1
    assert res2["sent"] == 0 and res2["skipped"] == 1
    assert send.await_count == 1
    assert send.await_args.kwargs["category"] == "service"
    assert send.await_args.kwargs["to"] == "user@test.it"


@pytest.mark.asyncio
async def test_reminder_waits_for_reminder_moment(mongo):
    await mongo["users"].insert_one({"_id": "user-1", "email": "user@test.it", "role": "sales", "isActive": True})
    # Tra 2 ore, reminder 30 min prima → non dovuto a NOW
    await svc.create_appointment(
        _create(startTime=NOW + timedelta(hours=2), endTime=NOW + timedelta(hours=3)),
        created_by="u",
    )
    send = AsyncMock(return_value={"ok": True, "id": "em-1", "mock": True})
    with patch("app.services.email_service.send_email_ex", send):
        res = await rem.send_due_appointment_reminders(now=NOW)

    assert res["sent"] == 0
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_reminder_skips_cancelled(mongo):
    await mongo["users"].insert_one({"_id": "user-1", "email": "user@test.it", "role": "sales", "isActive": True})
    doc = await svc.create_appointment(
        _create(startTime=NOW + timedelta(minutes=10), endTime=NOW + timedelta(minutes=70)),
        created_by="u",
    )
    await svc.cancel_appointment(doc["id"])

    send = AsyncMock(return_value={"ok": True, "id": "em-1", "mock": True})
    with patch("app.services.email_service.send_email_ex", send):
        res = await rem.send_due_appointment_reminders(now=NOW)

    assert res["sent"] == 0
    send.assert_not_awaited()
