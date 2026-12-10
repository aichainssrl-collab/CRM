"""
P11 — send_sequence_email: il job `email-sequence` deve consegnare davvero
lo step di sequenza al lead, passando dall'unico punto di invio
(`email_sequence_service._deliver_step`) così valgono dedup, opt-out,
outbox (F14) e retry.
"""
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError
from unittest.mock import AsyncMock

from app.services import email_sequence_service as seq
from app.services import email_outbox_service as outbox
from app.services import suppression_service as supp
from app.services.email_service import send_sequence_email

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")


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

    name = f"crm-p11-test-{uuid4().hex}"
    database = client[name]
    for mod in (seq, outbox, supp):
        monkeypatch.setattr(mod, "db", database)
    yield database
    await client.drop_database(name)
    client.close()


@pytest.fixture
def email_mock(monkeypatch):
    mock = AsyncMock(return_value={"ok": True, "id": "em-1", "mock": True, "error": None, "from": "test"})
    monkeypatch.setattr("app.services.email_service.send_email_ex", mock)
    monkeypatch.setattr("app.services.email_outbox_service.send_email_ex", mock)
    return mock


async def _seed(mongo, *, requires_approval=False):
    await mongo["leads"].insert_one({
        "_id": "lead-1",
        "email": "mario@studio.it",
        "firstName": "Mario",
        "deletedAt": None,
    })
    doc = await seq.create_sequence(
        {
            "name": "Benvenuto",
            "steps": [
                {"subject": "S0", "bodyHtml": "<p>0</p>", "delayDays": 0},
                {"subject": "S1", "bodyHtml": "<p>1</p>", "delayDays": 3},
            ],
            "isActive": True,
            "requiresApproval": requires_approval,
        },
        created_by="u1",
    )
    await mongo["email_sequences"].update_one({"_id": doc["id"]}, {"$set": {"isActive": True}})
    return doc["id"]


@pytest.mark.asyncio
async def test_sequence_not_found(mongo, email_mock):
    assert await send_sequence_email("lead-1", "inesistente", 0) is False
    email_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_lead_not_enrolled(mongo, email_mock):
    seq_id = await _seed(mongo)
    assert await send_sequence_email("lead-sconosciuto", seq_id, 0) is False
    email_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_delivers_step_and_records_send(mongo, email_mock):
    seq_id = await _seed(mongo)
    await seq.enroll_lead(seq_id, "lead-1")  # consegna lo step 0

    email_mock.reset_mock()
    assert await send_sequence_email("lead-1", seq_id, 0) is True  # dedup → "done"
    email_mock.assert_not_awaited()  # nessun secondo invio

    assert await mongo["email_sends"].count_documents({"stepIndex": 0}) == 1


@pytest.mark.asyncio
async def test_wrong_step_is_skipped(mongo, email_mock):
    seq_id = await _seed(mongo)
    await seq.enroll_lead(seq_id, "lead-1")  # currentStep = 0

    # Lo step 1 non è quello corrente: nessun invio
    email_mock.reset_mock()
    assert await send_sequence_email("lead-1", seq_id, 1) is False
    email_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_queues_in_outbox_when_approval_required(mongo, email_mock):
    seq_id = await _seed(mongo, requires_approval=True)
    # enroll accoda lo step 0: qui consegniamo lo step 0 di un nuovo lead
    await mongo["leads"].insert_one({"_id": "lead-2", "email": "anna@studio.it", "deletedAt": None})
    doc = await seq.enroll_lead(seq_id, "lead-2")
    assert doc is not None

    # L'iscrizione è già a step 0 accodato: ripetere non crea code doppie
    assert await send_sequence_email("lead-2", seq_id, 0) is True
    assert await mongo["email_outbox"].count_documents({"status": "pending"}) == 1


@pytest.mark.asyncio
async def test_delivers_via_process_path_end_to_end(mongo, email_mock):
    """Consegna reale: lead iscritto a step 0, job consegna e registra."""
    seq_id = await _seed(mongo)
    # Iscrizione senza invio automatico: solo push dell'enrollment
    await mongo["email_sequences"].update_one(
        {"_id": seq_id},
        {"$set": {"enrollments": [{
            "id": "enr-1",
            "leadId": "lead-1",
            "leadEmail": "mario@studio.it",
            "currentStep": 0,
            "status": "active",
            "sendAttempts": 0,
            "nextSendAt": None,
        }]}},
    )

    assert await send_sequence_email("lead-1", seq_id, 0) is True
    assert email_mock.await_count == 1
    assert await mongo["email_sends"].count_documents({"stepIndex": 0, "enrollmentId": "enr-1"}) == 1
