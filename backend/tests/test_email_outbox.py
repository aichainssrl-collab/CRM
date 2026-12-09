"""
F14 — Outbox con approvazione: gli step di sequenza attendono l'approvazione
umana prima dell'invio, con contesto per la revisione.

Reusa la semantica HITL di `agent_governance` (decisione lato server
verificata, come da P8). L'invio automatico è una scelta esplicita per
sequenza (`requiresApproval=False`).
"""
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.services import email_outbox_service as outbox
from app.services import email_sequence_service as svc

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

SEQ_ID = "seq-1"
LEAD_ID = "lead-1"
ENR_ID = "enr-1"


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

    name = f"crm-outbox-test-{uuid4().hex}"
    database = client[name]
    monkeypatch.setattr(svc, "db", database)
    monkeypatch.setattr(outbox, "db", database)
    import app.services.suppression_service as supp
    monkeypatch.setattr(supp, "db", database)
    import app.services.email_sequence_service as ess
    monkeypatch.setattr(ess, "db", database)
    yield database
    await client.drop_database(name)
    client.close()


@pytest.fixture
def send(monkeypatch):
    """Simula l'invio reale: ritorna un email-id."""
    result = {"ok": True, "id": "email-1", "mock": True, "error": None, "from": "f"}
    mock = AsyncMock(return_value=result)
    monkeypatch.setattr(outbox, "send_email_ex", mock)
    monkeypatch.setattr(svc, "send_email", AsyncMock(return_value="email-1"))
    return mock


async def _seed(mongo, *, requires_approval=True, enrollments=None):
    await mongo["leads"].insert_one({
        "_id": LEAD_ID,
        "email": "mario@studio.it",
        "firstName": "Mario",
        "lastName": "Rossi",
        "companyName": "Studio Rossi",
        "source": "form",
        "score": 72,
        "deletedAt": None,
    })
    seq = {
        "_id": SEQ_ID,
        "name": "Benvenuto",
        "isActive": True,
        "deletedAt": None,
        "steps": [
            {"subject": "Step {firstName}", "bodyHtml": "<p>Ciao {firstName}</p>", "delayDays": 0},
            {"subject": "Step 2", "bodyHtml": "<p>Secondo</p>", "delayDays": 0},
        ],
        "enrollments": enrollments if enrollments is not None else [{
            "id": ENR_ID,
            "leadId": LEAD_ID,
            "leadEmail": "mario@studio.it",
            "currentStep": 0,
            "status": "active",
            "nextSendAt": datetime.now(timezone.utc) - timedelta(minutes=1),
            "sendAttempts": 0,
            "completedAt": None,
        }],
    }
    if requires_approval is not None:
        seq["requiresApproval"] = requires_approval
    await mongo["email_sequences"].insert_one(seq)


def _enrollment(**overrides):
    now = datetime.now(timezone.utc)
    return {
        "id": ENR_ID,
        "leadId": LEAD_ID,
        "leadEmail": "mario@studio.it",
        "currentStep": 0,
        "status": "active",
        "nextSendAt": now - timedelta(minutes=1),
        "sendAttempts": 0,
        "completedAt": None,
        **overrides,
    }


async def _stored(mongo, index=0):
    doc = await mongo["email_sequences"].find_one({"_id": SEQ_ID})
    return doc["enrollments"][index]


# ── coda invece invio diretto ────────────────────────────────────

@pytest.mark.asyncio
async def test_due_step_goes_to_outbox_not_sent(mongo, send):
    """F14: con approvazione richiesta, lo step entra in outbox e non parte."""
    await _seed(mongo)

    processed = await svc.process_due_enrollments()

    assert processed == 0
    send.assert_not_awaited()
    items = await outbox.list_items(status="pending")
    assert len(items) == 1
    item = items[0]
    assert item["to"] == "mario@studio.it"
    assert "Ciao Mario" in item["bodyHtml"]
    assert item["status"] == "pending"
    # contesto per la revisione (F14)
    assert item["context"]["companyName"] == "Studio Rossi"
    assert item["context"]["source"] == "form"


@pytest.mark.asyncio
async def test_queue_is_idempotent(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    await svc.process_due_enrollments()
    items = await outbox.list_items(status="pending")
    assert len(items) == 1


@pytest.mark.asyncio
async def test_footer_with_unsubscribe_present_in_queued_email(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    items = await outbox.list_items(status="pending")
    assert "unsubscribe?token=" in items[0]["bodyHtml"]
    assert "Disiscriviti" in items[0]["bodyHtml"]


# ── decisioni ────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_approve_sends_and_advances(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    item = (await outbox.list_items(status="pending"))[0]

    result = await outbox.approve(item["id"], user_id="u1")

    assert result["ok"] is True
    send.assert_awaited_once()
    assert send.await_args.kwargs["to"] == "mario@studio.it"
    stored = await mongo["email_outbox"].find_one({"_id": item["id"]})
    assert stored["status"] == "sent"
    assert stored["decidedBy"] == "u1"
    # invio registrato (P1) e avanzamento
    assert await mongo["email_sends"].count_documents({"enrollmentId": ENR_ID}) == 1
    enr = await _stored(mongo)
    assert enr["currentStep"] == 1


@pytest.mark.asyncio
async def test_reject_skips_step(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    item = (await outbox.list_items(status="pending"))[0]

    result = await outbox.reject(item["id"], user_id="u1")

    assert result["status"] == "rejected"
    send.assert_not_awaited()
    assert await mongo["email_sends"].count_documents({}) == 0
    enr = await _stored(mongo)
    assert enr["currentStep"] == 1  # lo step salta, la sequenza continua


@pytest.mark.asyncio
async def test_edit_pending_item_before_approve(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    item = (await outbox.list_items(status="pending"))[0]

    edited = await outbox.edit_item(item["id"], subject="Nuovo oggetto", body_html="<p>Riscritta</p>", user_id="u1")
    assert edited["subject"] == "Nuovo oggetto"

    await outbox.approve(item["id"], user_id="u1")
    assert send.await_args.kwargs["subject"] == "Nuovo oggetto"
    assert "Riscritta" in send.await_args.kwargs["html"]


@pytest.mark.asyncio
async def test_cannot_decide_twice(mongo, send):
    await _seed(mongo)
    await svc.process_due_enrollments()
    item = (await outbox.list_items(status="pending"))[0]

    await outbox.approve(item["id"], user_id="u1")
    second = await outbox.approve(item["id"], user_id="u1")

    assert second is None
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_send_returns_to_pending(mongo, monkeypatch):
    await _seed(mongo)
    monkeypatch.setattr(outbox, "send_email_ex", AsyncMock(return_value={"ok": False, "error": "F4: footer mancante"}))
    monkeypatch.setattr(svc, "send_email", AsyncMock(return_value=None))
    await svc.process_due_enrollments()
    item = (await outbox.list_items(status="pending"))[0]

    result = await outbox.approve(item["id"], user_id="u1")

    assert result["ok"] is False
    stored = await mongo["email_outbox"].find_one({"_id": item["id"]})
    assert stored["status"] == "pending"  # torna revisionabile


# ── modalità automatica (scelta esplicita) ───────────────────────

@pytest.mark.asyncio
async def test_auto_mode_sends_immediately(mongo, send):
    await _seed(mongo, requires_approval=False)

    processed = await svc.process_due_enrollments()

    assert processed == 1
    assert svc.send_email.await_count >= 1  # invio diretto, senza outbox
    assert await mongo["email_outbox"].count_documents({}) == 0


@pytest.mark.asyncio
async def test_default_requires_approval(mongo, send):
    """Senza il campo, la sequenza richiede approvazione (l'auto è esplicita)."""
    await _seed(mongo, requires_approval=None)

    await svc.process_due_enrollments()

    send.assert_not_awaited()
    assert await mongo["email_outbox"].count_documents({"status": "pending"}) == 1
