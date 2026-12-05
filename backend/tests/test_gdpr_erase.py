"""
P9 — la cancellazione GDPR anonimizza i dati personali in TUTTE le collezioni,
lasciando solo l'hash dell'email per rispettare l'opt-out (F1).

Serve un MongoDB reale (vedi test_email_sequence_service.py).
"""
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.services.gdpr_service import gdpr_erase, gdpr_export
from app.services.suppression_service import is_suppressed, email_hash, normalize_email

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

LEAD_ID = "lead-1"
EMAIL = "mario@example.com"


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

    name = f"crm-gdpr-test-{uuid4().hex}"
    database = client[name]

    import app.services.gdpr_service as g
    import app.services.suppression_service as s
    import app.services.activity_service as a
    monkeypatch.setattr(g, "db", database)
    monkeypatch.setattr(s, "db", database)
    monkeypatch.setattr(a, "db", database)

    yield database
    await client.drop_database(name)
    client.close()


async def _seed(mongo):
    await mongo["leads"].insert_one({
        "_id": LEAD_ID,
        "email": EMAIL,
        "firstName": "Mario",
        "lastName": "Rossi",
        "phone": "+39000111222",
        "companyName": "Studio Rossi",
        "roleTitle": "Partner",
        "notes": "Contattato a mano",
        "customFields": {"k": "v"},
        "linkedinUrl": "https://linkedin.com/in/mario",
        "deletedAt": None,
    })
    await mongo["activities"].insert_one({
        "_id": "act-1", "leadId": LEAD_ID,
        "title": "Call con Mario Rossi", "body": "Parlato con mario@example.com",
        "metadata": {"formType": "contact", "ip": "1.2.3.4"},
    })
    await mongo["tasks"].insert_one({
        "_id": "task-1", "leadId": LEAD_ID,
        "title": "Follow-up mario@example.com", "description": "Richiamare Mario Rossi",
    })
    await mongo["email_sequences"].insert_one({
        "_id": "seq-1", "deletedAt": None,
        "enrollments": [{
            "id": "enr-1", "leadId": LEAD_ID,
            "leadEmail": EMAIL, "leadName": "Mario Rossi",
            "status": "active", "currentStep": 0, "nextSendAt": None,
        }],
    })
    await mongo["email_sends"].insert_one({
        "_id": "send-1", "leadId": LEAD_ID, "sequenceId": "seq-1",
        "enrollmentId": "enr-1", "subject": "Ciao Mario Rossi",
    })
    await mongo["form_submissions"].insert_one({
        "_id": "form-1", "leadId": LEAD_ID, "email": EMAIL,
        "data": {"firstName": "Mario", "lastName": "Rossi", "email": EMAIL,
                 "message": "Vorrei info", "phone": "+39000111222"},
        "ip": "1.2.3.4", "userAgent": "Mozilla",
    })
    await mongo["bookings"].insert_one({
        "_id": "book-1", "leadId": LEAD_ID,
        "firstName": "Mario", "lastName": "Rossi", "email": EMAIL,
        "phone": "+39000111222", "message": "Demo per Studio Rossi",
    })
    await mongo["booking_slots"].insert_one({
        "_id": "slot-1", "bookedBy": EMAIL,
    })
    await mongo["whatsapp_conversations"].insert_one({
        "_id": "conv-1", "leadId": LEAD_ID,
        "phone": "+39000111222", "leadName": "Mario Rossi",
    })
    await mongo["whatsapp_messages"].insert_one({
        "_id": "wa-1", "conversationId": "conv-1",
        "body": "Ciao, sono Mario Rossi",
    })
    await mongo["notifications"].insert_one({
        "_id": "notif-1", "title": "Nuovo lead Mario Rossi",
        "body": "mario@example.com ha prenotato una demo",
    })
    await mongo["agent_sessions"].insert_one({
        "_id": "sess-1",
        "messages": [{"role": "user", "content": "Mostra i dettagli di mario@example.com"}],
        "lastEntity": {"type": "lead", "id": LEAD_ID, "email": EMAIL},
    })
    await mongo["agent_approvals"].insert_one({
        "_id": "appr-1", "tool": "send_email",
        "args": {"toEmail": EMAIL, "subject": "Ciao Mario", "body": "…"},
    })
    await mongo["agent_exports"].insert_one({
        "_id": "exp-1",
        "csv": f"email,firstName\n{EMAIL},Mario\n",
    })
    await mongo["invoices"].insert_one({
        "_id": "inv-1", "clientEmail": EMAIL, "clientName": "Mario Rossi",
        "number": "F-001",
    })


@pytest.mark.asyncio
async def test_erase_removes_pii_from_all_collections(mongo):
    await _seed(mongo)

    await gdpr_erase(LEAD_ID, erased_by_uid="admin-1")

    lead = await mongo["leads"].find_one({"_id": LEAD_ID})
    assert lead["firstName"] == "CANCELLATO"
    assert "deleted.invalid" in lead["email"]
    assert lead["phone"] is None
    assert lead["companyName"] is None
    assert lead["notes"] is None

    act = await mongo["activities"].find_one({"_id": "act-1"})
    assert "Mario" not in act["title"]
    assert "mario@example.com" not in act["body"]
    assert act["metadata"] == {}

    task = await mongo["tasks"].find_one({"_id": "task-1"})
    assert "mario@example.com" not in task["title"]
    assert "Mario Rossi" not in task["description"]

    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    enr = seq["enrollments"][0]
    assert enr["leadEmail"] is None
    assert "Mario" not in enr["leadName"]
    assert enr["status"] == "unsubscribed"

    send = await mongo["email_sends"].find_one({"_id": "send-1"})
    assert "Mario" not in send["subject"]

    form = await mongo["form_submissions"].find_one({"_id": "form-1"})
    assert form["email"] is None
    assert form["ip"] is None
    assert "Mario" not in form["data"]["firstName"]
    assert form["data"]["email"] is None

    book = await mongo["bookings"].find_one({"_id": "book-1"})
    assert book["email"] is None
    assert "Mario" not in book["firstName"]
    assert "Mario" not in book["message"]

    slot = await mongo["booking_slots"].find_one({"_id": "slot-1"})
    assert EMAIL not in slot["bookedBy"]

    conv = await mongo["whatsapp_conversations"].find_one({"_id": "conv-1"})
    assert conv["phone"] is None
    assert "Mario" not in conv["leadName"]

    wa = await mongo["whatsapp_messages"].find_one({"_id": "wa-1"})
    assert "Mario" not in wa["body"]

    notif = await mongo["notifications"].find_one({"_id": "notif-1"})
    assert "Mario" not in notif["title"]
    assert "mario@example.com" not in notif["body"]

    sess = await mongo["agent_sessions"].find_one({"_id": "sess-1"})
    assert "mario@example.com" not in sess["messages"][0]["content"]
    assert sess["lastEntity"].get("email") in (None, "[cancellato GDPR]")

    appr = await mongo["agent_approvals"].find_one({"_id": "appr-1"})
    assert appr["args"].get("toEmail") in (None, "[cancellato GDPR]")

    exp = await mongo["agent_exports"].find_one({"_id": "exp-1"})
    assert "mario@example.com" not in exp["csv"]


@pytest.mark.asyncio
async def test_erase_keeps_fiscal_documents(mongo):
    """Art. 17(3)(b): i documenti fiscali restano."""
    await _seed(mongo)
    await gdpr_erase(LEAD_ID, erased_by_uid="admin-1")
    inv = await mongo["invoices"].find_one({"_id": "inv-1"})
    assert inv["clientEmail"] == EMAIL
    assert inv["clientName"] == "Mario Rossi"


@pytest.mark.asyncio
async def test_erase_blocks_future_marketing_with_hash_only(mongo):
    """P9 + F1: l'opt-out sopravvive alla cancellazione senza conservare l'email."""
    await _seed(mongo)
    await gdpr_erase(LEAD_ID, erased_by_uid="admin-1")

    assert await is_suppressed(EMAIL) is True

    entry = await mongo["suppression_list"].find_one({"emailHash": email_hash(EMAIL)})
    assert entry is not None
    assert entry["email"] is None
    assert entry["reason"] == "gdpr_erasure"

    # Nessun documento conserva l'email in chiaro (a parte i documenti fiscali)
    for coll in ("leads", "activities", "tasks", "form_submissions", "bookings",
                 "email_sends", "whatsapp_conversations", "notifications"):
        docs = await mongo[coll].find({}).to_list(length=100)
        for doc in docs:
            assert EMAIL not in str(doc), f"{coll} conserva ancora l'email"


@pytest.mark.asyncio
async def test_erase_logs_deletion_with_actor(mongo):
    await _seed(mongo)
    await gdpr_erase(LEAD_ID, erased_by_uid="admin-1")
    log = await mongo["gdpr_consents"].find_one({"action": "deletion_completed"})
    assert log is not None
    assert log["grantedBy"] == "admin-1"


@pytest.mark.asyncio
async def test_export_covers_related_collections(mongo):
    await _seed(mongo)
    export = await gdpr_export(LEAD_ID)
    assert export["lead"]["email"] == EMAIL
    assert export["activities"]
    assert export["tasks"]
    assert export["email_enrollments"]
    assert export["email_sends"]
    assert export["form_submissions"]
    assert export["bookings"]
    assert export["whatsapp_conversations"]
    assert export["whatsapp_messages"]
    assert export["gdpr_consents"] == []
