"""
Test end-to-end del flusso sequenze e promemoria (P13).

MongoDB reale, servizi reali (sequenze, outbox F14, risposte F15, suppression,
promemoria, scheduler): solo il trasporto email (`send_email_ex`) è simulato.
Copro il percorso completo: iscrizione → invii/attese → avanzamento → fine,
con approvazione outbox, stop alla risposta, retry su invio fallito e i
promemoria task/appuntamenti fatti girare dallo scheduler.
"""
import os
from datetime import timedelta
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError
from unittest.mock import AsyncMock

from app.schemas.appointment import AppointmentCreate
from app.services import email_sequence_service as seq
from app.services import email_outbox_service as outbox
from app.services import suppression_service as supp
from app.services import reply_service as replies
from app.services import bounce_service as bounce
from app.services import appointment_service as appts
from app.services import appointment_reminder_service as appt_rem
from app.services import task_reminder_service as task_rem
from app.services import task_service as tasks_svc
from app.services import activity_service as acts
from app.services import notification_service as notif
from app.services import scheduler_service as sch
from app.services import audit_service as audit
from app.services.db_service import utcnow

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

MODULES_WITH_DB = (
    seq, outbox, supp, replies, bounce, appts, appt_rem,
    task_rem, tasks_svc, acts, notif, sch, audit,
)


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

    name = f"crm-e2e-flow-{uuid4().hex}"
    database = client[name]
    for mod in MODULES_WITH_DB:
        monkeypatch.setattr(mod, "db", database)
    monkeypatch.setattr(sch.settings, "SCHEDULER_SEQUENCES_INTERVAL", 60)
    monkeypatch.setattr(sch.settings, "SCHEDULER_TASK_REMINDERS_INTERVAL", 60)
    monkeypatch.setattr(sch.settings, "SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL", 60)
    yield database
    await client.drop_database(name)
    client.close()


@pytest.fixture
def email_mock(monkeypatch):
    """Sostituisce solo il trasporto email (choke point send_email_ex)."""
    mock = AsyncMock(return_value={"ok": True, "id": "em-1", "mock": True, "error": None, "from": "test"})
    monkeypatch.setattr("app.services.email_service.send_email_ex", mock)
    monkeypatch.setattr("app.services.email_outbox_service.send_email_ex", mock)
    return mock


async def _seed_lead(mongo, lead_id="lead-1", email="mario@studio.it"):
    await mongo["leads"].insert_one({
        "_id": lead_id,
        "email": email,
        "firstName": "Mario",
        "lastName": "Rossi",
        "companyName": "Studio Rossi",
        "assignedTo": "user-1",
        "deletedAt": None,
    })
    await mongo["users"].insert_one({
        "_id": "user-1",
        "email": "user@test.it",
        "role": "sales",
        "isActive": True,
    })


async def _seed_sequence(mongo, *, requires_approval=False, delays=(0, 3), active=True):
    doc = await seq.create_sequence(
        {
            "name": "Benvenuto",
            "steps": [
                {"subject": f"Step {i} per {{firstName}}", "bodyHtml": f"<p>Ciao {{firstName}}</p>", "delayDays": d}
                for i, d in enumerate(delays)
            ],
            "isActive": active,
            "requiresApproval": requires_approval,
        },
        created_by="user-1",
    )
    await mongo["email_sequences"].update_one({"_id": doc["id"]}, {"$set": {"isActive": active}})
    return doc["id"]


async def _enrollment(mongo, seq_id):
    doc = await mongo["email_sequences"].find_one({"_id": seq_id})
    return doc["enrollments"][0]


async def _force_due(mongo, seq_id):
    """Rende di nuovo inviabile lo step corrente (per simulare il passare del tempo)."""
    await mongo["email_sequences"].update_one(
        {"_id": seq_id},
        {"$set": {"enrollments.0.nextSendAt": utcnow() - timedelta(minutes=5)}},
    )


# ── 1. Sequenza diretta: iscrizione → tutti gli step → completata ──

@pytest.mark.asyncio
async def test_e2e_sequence_direct_sends_all_steps_and_completes(mongo, email_mock):
    await _seed_lead(mongo)
    seq_id = await _seed_sequence(mongo, requires_approval=False, delays=(0, 3))

    await seq.enroll_lead(seq_id, "lead-1")
    enr = await _enrollment(mongo, seq_id)
    # Step 0 inviato subito all'iscrizione; l'avanzamento è di process_due
    assert enr["status"] == "active" and enr["currentStep"] == 0
    assert await mongo["email_sends"].count_documents({"enrollmentId": enr["id"]}) == 1

    # Primo tick: lo step 0 è già inviato → avanza allo step 1 (delay 3 giorni)
    await seq.process_due_enrollments()
    enr = await _enrollment(mongo, seq_id)
    assert enr["currentStep"] == 1 and enr["status"] == "active"
    assert email_mock.await_count == 1  # nessun nuovo invio

    # Lo step 1 diventa dovuto → inviato
    await _force_due(mongo, seq_id)
    await seq.process_due_enrollments()
    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "completed"

    sends = [d async for d in mongo["email_sends"].find({"enrollmentId": enr["id"]}).sort("stepIndex", 1)]
    assert [s["stepIndex"] for s in sends] == [0, 1]
    assert sends[0]["subject"] == "Step 0 per Mario"
    assert email_mock.await_count == 2
    # Gli invii di sequenza passano dal choke point come marketing
    assert email_mock.await_args.kwargs["category"] == "marketing"


# ── 2. Sequenza con approvazione (F14): coda → approva → invia ──

@pytest.mark.asyncio
async def test_e2e_sequence_outbox_approval_flow(mongo, email_mock):
    await _seed_lead(mongo)
    seq_id = await _seed_sequence(mongo, requires_approval=True, delays=(0, 3))

    await seq.enroll_lead(seq_id, "lead-1")
    # Niente invio diretto: la email attende in outbox
    email_mock.assert_not_awaited()
    pending = await mongo["email_outbox"].find_one({"status": "pending"})
    assert pending is not None and pending["stepIndex"] == 0
    assert pending["context"]["companyName"] == "Studio Rossi"

    result = await outbox.approve(pending["_id"], "user-1")
    assert result["ok"] is True and result["status"] == "sent"
    email_mock.assert_awaited_once()

    enr = await _enrollment(mongo, seq_id)
    assert enr["currentStep"] == 1  # avanzato allo step successivo
    assert enr["status"] == "active"
    assert await mongo["email_sends"].count_documents({"enrollmentId": enr["id"]}) == 1


# ── 3. Stop alla risposta + opt-out (F15): niente altri invii ──

@pytest.mark.asyncio
async def test_e2e_reply_stops_sequence_and_suppresses(mongo, email_mock):
    await _seed_lead(mongo)
    seq_id = await _seed_sequence(mongo, requires_approval=False, delays=(0, 3))

    await seq.enroll_lead(seq_id, "lead-1")  # step 0 inviato
    assert email_mock.await_count == 1

    # Arriva una risposta con opt-out: ferma le sequenze e va in suppression
    await replies.handle_inbound(
        {"from": "mario@studio.it", "to": ["sales@aichain.it"], "subject": "Re: Step 0"},
        text="Non contattarmi più, grazie.",
    )
    assert await supp.is_suppressed("mario@studio.it") is True
    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "unsubscribed"

    # Anche forzando lo stato a active e lo step dovuto, il choke point blocca
    await mongo["email_sequences"].update_one(
        {"_id": seq_id},
        {"$set": {"enrollments.0.nextSendAt": utcnow() - timedelta(minutes=5), "enrollments.0.status": "active"}},
    )
    await seq.process_due_enrollments()
    assert email_mock.await_count == 1  # ancora solo lo step 0
    assert await mongo["email_sends"].count_documents({"enrollmentId": {"$exists": True}}) == 1
    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "unsubscribed"  # rientrato nello stato corretto


# ── 4. Retry su invio fallito (P4): riprova, poi invia ──

@pytest.mark.asyncio
async def test_e2e_failed_send_retries_and_recovers(mongo, monkeypatch):
    await _seed_lead(mongo)
    seq_id = await _seed_sequence(mongo, requires_approval=False, delays=(0, 3))

    flaky = AsyncMock(side_effect=[
        {"ok": False, "id": None, "mock": True, "error": "transient", "from": "test"},
        {"ok": True, "id": "em-2", "mock": True, "error": None, "from": "test"},
    ])
    monkeypatch.setattr("app.services.email_service.send_email_ex", flaky)
    monkeypatch.setattr("app.services.email_outbox_service.send_email_ex", flaky)

    await seq.enroll_lead(seq_id, "lead-1")  # primo tentativo fallisce
    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "active"
    assert enr["sendAttempts"] == 1
    assert enr["currentStep"] == 0  # lo step resta fermo, riprova pianificata
    assert await mongo["email_sends"].count_documents({}) == 0

    # Il retry è pianificato (+1h): lo rendiamo di nuovo dovuto
    await _force_due(mongo, seq_id)
    processed = await seq.process_due_enrollments()
    assert processed == 1

    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "active"
    assert enr["currentStep"] == 1  # invio riuscito → avanzato
    assert enr["sendAttempts"] == 0
    assert await mongo["email_sends"].count_documents({"stepIndex": 0}) == 1
    assert flaky.await_count == 2


# ── 5. Promemoria task via scheduler (P13): inviato una sola volta ──

@pytest.mark.asyncio
async def test_e2e_task_reminder_via_scheduler(mongo, email_mock):
    await _seed_lead(mongo)
    await mongo["tasks"].insert_one({
        "_id": "task-1",
        "leadId": "lead-1",
        "title": "Chiamare Mario",
        "type": "call",
        "priority": "high",
        "status": "open",
        "dueDate": utcnow() - timedelta(hours=2),
        "assignedTo": "user-1",
        "deletedAt": None,
    })

    results = await sch.tick()
    by_job = {r["job"]: r for r in results}
    assert by_job[sch.JOB_TASK_REMINDERS]["status"] == "ok"
    assert by_job[sch.JOB_TASK_REMINDERS]["result"]["sent"] == 1

    assert email_mock.await_count == 1
    assert email_mock.await_args.kwargs["category"] == "service"
    assert email_mock.await_args.kwargs["to"] == "user@test.it"
    assert await mongo["task_reminders"].count_documents({"taskId": "task-1"}) == 1

    # Riesecuzione forzata del job: l'anti-duplicato non reinvia
    again = await sch.run_job_now(sch.JOB_TASK_REMINDERS, force=True)
    assert again["result"]["sent"] == 0 and again["result"]["skipped"] == 1
    assert email_mock.await_count == 1


# ── 6. Promemoria appuntamento via scheduler: inviato una sola volta ──

@pytest.mark.asyncio
async def test_e2e_appointment_reminder_via_scheduler(mongo, email_mock):
    await _seed_lead(mongo)
    await appts.create_appointment(
        AppointmentCreate(
            title="Demo Mario",
            leadId="lead-1",
            startTime=utcnow() + timedelta(minutes=10),
            endTime=utcnow() + timedelta(minutes=70),
            assignedTo="user-1",
            reminderMinutesBefore=30,
        ),
        created_by="user-1",
    )

    results = await sch.tick()
    by_job = {r["job"]: r for r in results}
    assert by_job[sch.JOB_APPOINTMENT_REMINDERS]["status"] == "ok"
    assert by_job[sch.JOB_APPOINTMENT_REMINDERS]["result"]["sent"] == 1

    assert email_mock.await_count == 1
    assert "Demo Mario" in email_mock.await_args.kwargs["subject"]
    assert await mongo["appointment_reminders"].count_documents({"bucket": "upcoming"}) == 1

    again = await sch.run_job_now(sch.JOB_APPOINTMENT_REMINDERS, force=True)
    assert again["result"]["sent"] == 0 and again["result"]["skipped"] == 1
    assert email_mock.await_count == 1


# ── 7. Tick completo: sequenza scaduta + promemoria in un colpo solo ──

@pytest.mark.asyncio
async def test_e2e_scheduler_tick_runs_sequences_and_reminders_together(mongo, email_mock):
    await _seed_lead(mongo)
    seq_id = await _seed_sequence(mongo, requires_approval=False, delays=(0, 3))
    await seq.enroll_lead(seq_id, "lead-1")  # step 0 inviato
    await seq.process_due_enrollments()     # avanza allo step 1 (tra 3 giorni)
    await _force_due(mongo, seq_id)         # lo step 1 diventa dovuto

    await mongo["tasks"].insert_one({
        "_id": "task-1",
        "leadId": "lead-1",
        "title": "Follow-up",
        "type": "call",
        "priority": "high",
        "status": "open",
        "dueDate": utcnow() - timedelta(hours=1),
        "assignedTo": "user-1",
        "deletedAt": None,
    })

    results = await sch.tick()
    by_job = {r["job"]: r for r in results}
    assert by_job[sch.JOB_SEQUENCES]["status"] == "ok"
    assert by_job[sch.JOB_SEQUENCES]["result"]["processed"] == 1  # step 1 inviato
    assert by_job[sch.JOB_TASK_REMINDERS]["result"]["sent"] == 1

    # 1 (step 0 all'iscrizione) + 1 (step 1 dal tick) + 1 (promemoria task)
    assert email_mock.await_count == 3
    enr = await _enrollment(mongo, seq_id)
    assert enr["status"] == "completed"
