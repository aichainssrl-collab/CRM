"""
Test del servizio sequenze su un MongoDB reale (solo l'invio email è simulato).

Serve un MongoDB vero: le date lette da Motor non hanno fuso orario e gli
aggiornamenti atomici degli array non si possono simulare in modo affidabile.
Ogni test usa un database temporaneo, eliminato alla fine. MONGODB_URI viene
ignorato di proposito, perché può puntare a un database reale.
"""
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.services import email_sequence_service as svc

SEQ_ID = "seq-1"
LEAD_ID = "lead-1"
ENR_ID = "enr-1"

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

    name = f"crm-seqtest-{uuid4().hex}"
    database = client[name]
    monkeypatch.setattr(svc, "db", database)
    import app.services.suppression_service as supp
    monkeypatch.setattr(supp, "db", database)
    yield database
    await client.drop_database(name)
    client.close()


@pytest.fixture
def send(monkeypatch):
    mock = AsyncMock(return_value="email-1")
    monkeypatch.setattr(svc, "send_email", mock)
    return mock


async def _seed(mongo, *, active=True, enrollments=(), delays=(0, 3), lead=None):
    await mongo["leads"].insert_one({
        "_id": LEAD_ID,
        "email": "mario@example.com",
        "firstName": "Mario",
        "companyName": "Studio Rossi",
        "deletedAt": None,
        **(lead or {}),
    })
    await mongo["email_sequences"].insert_one({
        "_id": SEQ_ID,
        "name": "Test",
        "isActive": active,
        # F14: questi test coprono il recapito (P1-P4), quindi invio diretto
        "requiresApproval": False,
        "steps": [
            {"subject": f"Step {i}", "bodyHtml": "<p>{firstName} {company}</p>", "delayDays": d}
            for i, d in enumerate(delays)
        ],
        "enrollments": list(enrollments),
        "deletedAt": None,
    })


def _enrollment(**overrides):
    now = datetime.now(timezone.utc)
    return {
        "id": ENR_ID,
        "leadId": LEAD_ID,
        "leadEmail": "mario@example.com",
        "currentStep": 0,
        "status": "active",
        "startedAt": now - timedelta(days=1),
        "nextSendAt": now - timedelta(minutes=5),
        "completedAt": None,
        **overrides,
    }


async def _stored(mongo, index=0):
    doc = await mongo["email_sequences"].find_one({"_id": SEQ_ID})
    return doc["enrollments"][index]


async def _make_due(mongo):
    await mongo["email_sequences"].update_one(
        {"_id": SEQ_ID},
        {"$set": {"enrollments.0.nextSendAt": datetime.now(timezone.utc) - timedelta(minutes=1)}},
    )


# ── P1: l'invio viene registrato ───────────────────────────────

@pytest.mark.asyncio
async def test_enroll_sends_and_records_first_step(mongo, send):
    await _seed(mongo)

    enrollment = await svc.enroll_lead(SEQ_ID, LEAD_ID)

    assert enrollment["status"] == "active"
    send.assert_awaited_once()
    record = await mongo["email_sends"].find_one({})
    assert record["sequenceId"] == SEQ_ID
    assert record["leadId"] == LEAD_ID
    assert record["stepIndex"] == 0


@pytest.mark.asyncio
async def test_first_step_is_not_sent_twice(mongo, send):
    await _seed(mongo)
    await svc.enroll_lead(SEQ_ID, LEAD_ID)

    assert await svc.process_due_enrollments() == 0

    send.assert_awaited_once()
    assert (await _stored(mongo))["currentStep"] == 1


@pytest.mark.asyncio
async def test_lead_without_company_or_name_can_receive_email(mongo, send):
    """create_lead salva i campi vuoti come None, non li omette."""
    await _seed(mongo, lead={"companyName": None, "firstName": None, "lastName": None})

    enrollment = await svc.enroll_lead(SEQ_ID, LEAD_ID)

    send.assert_awaited_once()
    assert "None" not in send.await_args.kwargs["html"]
    assert enrollment["leadName"] == "mario@example.com"


@pytest.mark.asyncio
async def test_new_enrollment_after_completion_sends_every_step(mongo, send):
    await _seed(mongo, delays=(0, 0))
    for _ in range(2):
        await svc.enroll_lead(SEQ_ID, LEAD_ID)
        await svc.process_due_enrollments()
        await svc.process_due_enrollments()

    assert [c.kwargs["subject"] for c in send.await_args_list] == ["Step 0", "Step 1"] * 2


# ── P2: date lette da MongoDB senza fuso orario ────────────────

@pytest.mark.asyncio
async def test_due_step_is_sent_and_advanced(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])

    assert await svc.process_due_enrollments() == 1

    send.assert_awaited_once()
    stored = await _stored(mongo)
    assert stored["currentStep"] == 1
    assert stored["nextSendAt"] > datetime.utcnow() + timedelta(days=2)


@pytest.mark.asyncio
async def test_future_step_is_not_sent(mongo, send):
    future = datetime.now(timezone.utc) + timedelta(days=1)
    await _seed(mongo, enrollments=[_enrollment(nextSendAt=future)])

    assert await svc.process_due_enrollments() == 0

    send.assert_not_awaited()
    assert (await _stored(mongo))["currentStep"] == 0


# ── P3: opt-out e attivazione ──────────────────────────────────

@pytest.mark.asyncio
async def test_inactive_sequence_sends_only_after_activation(mongo, send):
    await _seed(mongo, active=False)

    assert await svc.enroll_lead(SEQ_ID, LEAD_ID)
    await svc.process_due_enrollments()
    send.assert_not_awaited()

    await svc.set_active(SEQ_ID, True)
    assert await svc.process_due_enrollments() == 1
    send.assert_awaited_once()


@pytest.mark.asyncio
async def test_manual_advance_does_not_send_if_sequence_is_inactive(mongo, send):
    await _seed(mongo, active=False, enrollments=[_enrollment()], delays=(0, 0))

    advanced = await svc.advance_enrollment(SEQ_ID, ENR_ID)

    assert advanced["currentStep"] == 1
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_unsubscribed_lead_cannot_be_enrolled_again(mongo, send):
    await _seed(mongo, enrollments=[_enrollment(status="unsubscribed")])

    with pytest.raises(svc.EnrollmentConflictError):
        await svc.enroll_lead(SEQ_ID, LEAD_ID)

    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_opt_out_applies_to_recreated_lead_with_same_email(mongo, send):
    await _seed(mongo, enrollments=[
        _enrollment(leadId="old-lead", leadEmail=" MARIO@example.com ", status="unsubscribed"),
    ])

    with pytest.raises(svc.EnrollmentConflictError):
        await svc.enroll_lead(SEQ_ID, LEAD_ID)

    send.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["resume_enrollment", "pause_enrollment"])
async def test_unsubscribed_is_final(mongo, send, action):
    """Anche la pausa va bloccata: pausa + ripresa riattiverebbe l'iscrizione."""
    await _seed(mongo, enrollments=[_enrollment(status="unsubscribed")])

    with pytest.raises(svc.EnrollmentConflictError):
        await getattr(svc, action)(SEQ_ID, ENR_ID)

    assert (await _stored(mongo))["status"] == "unsubscribed"


@pytest.mark.asyncio
async def test_pause_resume_and_unsubscribe_still_work(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])

    assert (await svc.pause_enrollment(SEQ_ID, ENR_ID))["status"] == "paused"
    assert (await svc.resume_enrollment(SEQ_ID, ENR_ID))["status"] == "active"
    assert (await svc.unsubscribe_enrollment(SEQ_ID, ENR_ID))["status"] == "unsubscribed"
    assert await svc.pause_enrollment(SEQ_ID, "missing") is None


@pytest.mark.asyncio
async def test_completed_enrollment_can_be_unsubscribed(mongo, send):
    await _seed(mongo, enrollments=[_enrollment(status="completed")])

    assert (await svc.unsubscribe_enrollment(SEQ_ID, ENR_ID))["status"] == "unsubscribed"


@pytest.mark.asyncio
async def test_unsubscribe_during_send_is_not_overwritten(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])

    async def unsubscribe_while_sending(**kwargs):
        await svc.unsubscribe_enrollment(SEQ_ID, ENR_ID)
        return "email-1"

    send.side_effect = unsubscribe_while_sending
    await svc.process_due_enrollments()

    stored = await _stored(mongo)
    assert stored["status"] == "unsubscribed"
    assert stored["nextSendAt"] is None


@pytest.mark.asyncio
async def test_unsubscribe_during_batch_stops_later_send(mongo, send):
    """La disiscrizione vale anche se arriva dopo l'inizio dell'elaborazione."""
    await mongo["leads"].insert_one(
        {"_id": "lead-2", "email": "anna@example.com", "deletedAt": None}
    )
    await _seed(mongo, enrollments=[
        _enrollment(),
        _enrollment(id="enr-2", leadId="lead-2", leadEmail="anna@example.com"),
    ])

    async def unsubscribe_second(**kwargs):
        await svc.unsubscribe_enrollment(SEQ_ID, "enr-2")
        return "email-1"

    send.side_effect = unsubscribe_second
    await svc.process_due_enrollments()

    assert [c.kwargs["to"] for c in send.await_args_list] == ["mario@example.com"]


@pytest.mark.asyncio
async def test_old_reenrollment_after_opt_out_is_not_sent(mongo, send):
    """Iscrizioni create dal vecchio bug: attive accanto a una disiscrizione."""
    await _seed(mongo, enrollments=[
        _enrollment(id="old", status="unsubscribed"),
        _enrollment(),
    ])

    assert await svc.process_due_enrollments() == 0

    send.assert_not_awaited()
    assert (await _stored(mongo, 1))["status"] == "unsubscribed"


# ── P4: invio fallito ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_failed_send_keeps_step_and_schedules_retry(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])
    send.return_value = None

    assert await svc.process_due_enrollments() == 0

    stored = await _stored(mongo)
    assert stored["currentStep"] == 0
    assert stored["status"] == "active"
    assert stored["nextSendAt"] > datetime.utcnow()
    assert await mongo["email_sends"].count_documents({}) == 0


@pytest.mark.asyncio
async def test_retry_uses_same_idempotency_key_then_advances(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])
    send.side_effect = [None, "email-1"]

    await svc.process_due_enrollments()
    await _make_due(mongo)
    assert await svc.process_due_enrollments() == 1

    keys = [c.kwargs["idempotency_key"] for c in send.await_args_list]
    assert len(keys) == 2 and keys[0] == keys[1]
    stored = await _stored(mongo)
    assert stored["currentStep"] == 1
    assert stored["sendAttempts"] == 0


@pytest.mark.asyncio
async def test_enrollment_is_paused_after_max_failures_and_can_resume(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])
    send.return_value = None

    for _ in range(svc.MAX_SEND_ATTEMPTS):
        await _make_due(mongo)
        await svc.process_due_enrollments()

    stored = await _stored(mongo)
    assert stored["status"] == "paused"
    assert stored["currentStep"] == 0

    resumed = await svc.resume_enrollment(SEQ_ID, ENR_ID)
    assert resumed["status"] == "active"
    assert resumed["sendAttempts"] == 0


@pytest.mark.asyncio
async def test_failed_first_send_keeps_enrollment_for_retry(mongo, send):
    await _seed(mongo)
    send.side_effect = [None, "email-1"]

    enrollment = await svc.enroll_lead(SEQ_ID, LEAD_ID)
    assert enrollment["currentStep"] == 0

    await _make_due(mongo)
    assert await svc.process_due_enrollments() == 1
    assert (await _stored(mongo))["currentStep"] == 1


@pytest.mark.asyncio
async def test_error_on_one_enrollment_does_not_block_others(mongo, send):
    await mongo["leads"].insert_one(
        {"_id": "lead-2", "email": "anna@example.com", "deletedAt": None}
    )
    await _seed(mongo, enrollments=[
        _enrollment(),
        _enrollment(id="enr-2", leadId="lead-2", leadEmail="anna@example.com"),
    ])
    send.side_effect = [RuntimeError("boom"), "email-2"]

    assert await svc.process_due_enrollments() == 1

    assert (await _stored(mongo, 0))["currentStep"] == 0
    assert (await _stored(mongo, 1))["currentStep"] == 1


@pytest.mark.asyncio
async def test_missing_lead_pauses_enrollment(mongo, send):
    await _seed(mongo, enrollments=[_enrollment(leadId="missing", leadEmail="x@example.com")])

    assert await svc.process_due_enrollments() == 0

    send.assert_not_awaited()
    assert (await _stored(mongo))["status"] == "paused"


@pytest.mark.asyncio
async def test_removed_step_completes_enrollment(mongo, send):
    await _seed(mongo, enrollments=[_enrollment(currentStep=5)])

    assert await svc.process_due_enrollments() == 0

    send.assert_not_awaited()
    assert (await _stored(mongo))["status"] == "completed"


# ── F1: lista "non contattare" ──────────────────────────────────

@pytest.mark.asyncio
async def test_suppressed_lead_cannot_be_enrolled(mongo, send):
    from app.services.suppression_service import add_suppression
    await add_suppression("mario@example.com", reason="manual")
    await _seed(mongo, enrollments=[])

    with pytest.raises(svc.EnrollmentConflictError):
        await svc.enroll_lead(SEQ_ID, LEAD_ID)
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_suppressed_lead_stops_active_enrollment(mongo, send):
    from app.services.suppression_service import add_suppression
    await _seed(mongo, enrollments=[_enrollment()])
    await add_suppression("mario@example.com", reason="unsubscribed")

    assert await svc.process_due_enrollments() == 0

    send.assert_not_awaited()
    assert (await _stored(mongo))["status"] == "unsubscribed"


@pytest.mark.asyncio
async def test_unsubscribe_enrollment_adds_global_suppression(mongo, send):
    """La disiscrizione da una sequenza è un opt-out per tutti gli invii marketing (F1)."""
    from app.services.suppression_service import is_suppressed
    await _seed(mongo, enrollments=[_enrollment()])

    await svc.unsubscribe_enrollment(SEQ_ID, ENR_ID)

    assert await is_suppressed("mario@example.com") is True


@pytest.mark.asyncio
async def test_marketing_step_contains_unsubscribe_link(mongo, send):
    await _seed(mongo, enrollments=[_enrollment()])

    await svc.process_due_enrollments()

    html = send.await_args.kwargs.get("html") or send.await_args.args[2]
    assert "unsubscribe?token=" in html
    assert "Disiscriviti" in html
