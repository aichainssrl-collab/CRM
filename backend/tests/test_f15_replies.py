"""
F15 — Gestione risposte email.

- Classificazione deterministica (interessato / obiezione / non ora / opt-out /
  fuori ufficio / rimbalzo) con fallback `other`.
- Stop della sequenza appena arriva una risposta (pausa per fuori ufficio e
  rimbalzi, così l'iscrizione resta ripristinabile).
- Opt-out riconosciuto dal testo → suppression list globale + notifica admin.
- Richiesta di prezzo/contratto → passaggio a umano (task + notifica).
- Le email in outbox in attesa di approvazione per quel contatto vengono annullate.
"""
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError
from unittest.mock import AsyncMock, patch

from app.services import reply_service as rs
from app.services import bounce_service as bs
from app.services import suppression_service as supp

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

LEAD_EMAIL = "mario@studio.it"


def _received_event(frm: str, subject: str = "Re: proposta") -> dict:
    return {
        "type": "email.received",
        "created_at": "2030-01-01T10:00:00.000Z",
        "data": {
            "email_id": "em-in-1",
            "message_id": "<abc@x>",
            "from": frm,
            "to": ["sales@aichain.it"],
            "subject": subject,
        },
    }


# â”€â”€ Classificazione (senza Mongo) â€”â€”

def test_classify_opt_out_it():
    cls, needs_human = rs.classify_reply("Re: proposta", "Per favore non contattarmi più, grazie.")
    assert cls == rs.CLASS_OPT_OUT
    assert needs_human is False


def test_classify_opt_out_en():
    cls, _ = rs.classify_reply("Re: hello", "Please remove me from your list.")
    assert cls == rs.CLASS_OPT_OUT


def test_classify_out_of_office_wins_over_footer_unsubscribe():
    body = (
        "Sono fuori ufficio fino al 20. "
        "Per cancellarti dalla newsletter usa il link unsubscribe in fondo."
    )
    cls, _ = rs.classify_reply("Automatic reply: proposta", body)
    assert cls == rs.CLASS_OUT_OF_OFFICE


def test_classify_not_now():
    cls, _ = rs.classify_reply("", "Non è il momento giusto, riprova tra qualche mese.")
    assert cls == rs.CLASS_NOT_NOW


def test_classify_objection():
    cls, _ = rs.classify_reply("", "Non sono interessato, abbiamo già un fornitore.")
    assert cls == rs.CLASS_OBJECTION


def test_classify_interested():
    cls, _ = rs.classify_reply("", "Sì, sono interessato. Mandatemi maggiori informazioni.")
    assert cls == rs.CLASS_INTERESTED


def test_classify_bounce():
    cls, _ = rs.classify_reply("Undelivered Mail Returned", "This is the mail delivery subsystem.")
    assert cls == rs.CLASS_BOUNCE


def test_classify_other_fallback():
    cls, needs_human = rs.classify_reply("", "Grazie, buona giornata.")
    assert cls == rs.CLASS_OTHER
    assert needs_human is False


def test_needs_human_price_and_contract():
    cls, needs_human = rs.classify_reply("", "Quanto costa? Avete un preventivo e un contratto tipo?")
    assert needs_human is True
    assert cls == rs.CLASS_INTERESTED or cls == rs.CLASS_OTHER


def test_needs_human_call_request():
    _, needs_human = rs.classify_reply("", "Possiamo parlare? Chiamatemi quando volete.")
    assert needs_human is True


def test_quoted_text_ignored():
    body = "Ok, interessato.\n\n> non contattarmi più\n> unsubscribe"
    cls, _ = rs.classify_reply("", body)
    assert cls == rs.CLASS_INTERESTED


def test_unsubscribe_url_ignored():
    cls, _ = rs.classify_reply(
        "Newsletter",
        "Clicca qui per gestire le preferenze: https://crm.example.it/unsubscribe?t=abc",
    )
    assert cls == rs.CLASS_OTHER


# â”€â”€ Routing dell'evento email.received â€”â”€
# Il gate HTTP con firma Svix dello stesso endpoint è già coperto da
# test_f2_bounces.py; qui si verifica che l'evento instradi a reply_service.

@pytest.mark.asyncio
async def test_resend_event_routes_received_to_reply_service(mongo):
    await _seed(mongo)
    with patch.object(rs, "fetch_received_email", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = {"text": "Non contattarmi più, grazie."}
        result = await bs.handle_resend_event(_received_event(LEAD_EMAIL))

    assert result["handled"] == [LEAD_EMAIL]
    assert result["type"] == "email.received"
    stored = await mongo["email_replies"].find_one({"fromEmail": LEAD_EMAIL})
    assert stored is not None
    assert stored["classification"] == rs.CLASS_OPT_OUT


# â”€â”€ Gestione inbound (Mongo reale) â€”â”€

@pytest_asyncio.fixture
async def mongo(monkeypatch):
    client_m = AsyncIOMotorClient(TEST_MONGODB_URI, serverSelectionTimeoutMS=2000)
    try:
        await client_m.admin.command("ping")
    except ServerSelectionTimeoutError:
        client_m.close()
        if os.getenv("CI"):
            pytest.fail("MongoDB non raggiungibile: in CI questi test sono obbligatori")
        pytest.skip("MongoDB non raggiungibile")

    name = f"crm-f15-test-{uuid4().hex}"
    database = client_m[name]
    for mod in (rs, bs, supp):
        monkeypatch.setattr(mod, "db", database)
    import app.services.notification_service as ns
    import app.services.task_service as ts
    import app.services.activity_service as acts
    import app.services.email_outbox_service as outs
    import app.services.email_sequence_service as ess
    for mod in (ns, ts, acts, outs, ess):
        monkeypatch.setattr(mod, "db", database)
    yield database
    await client_m.drop_database(name)
    client_m.close()


async def _seed(mongo, email: str = LEAD_EMAIL):
    await mongo["leads"].insert_one({
        "_id": "lead-1", "email": email, "firstName": "Mario",
        "companyName": "Studio Rossi", "assignedTo": "sales-1", "deletedAt": None,
    })
    await mongo["users"].insert_one({
        "_id": "admin-1", "email": "admin@aichain.it", "role": "admin", "isActive": True,
    })
    await mongo["email_sequences"].insert_one({
        "_id": "seq-1", "isActive": True, "deletedAt": None,
        "enrollments": [{
            "id": "enr-1", "leadId": "lead-1", "leadEmail": email,
            "status": "active", "currentStep": 1, "nextSendAt": None,
        }],
    })


def _inbound(text: str, subject: str = "Re: proposta", frm: str = LEAD_EMAIL) -> dict:
    return {
        "email_id": "em-in-1",
        "message_id": "<abc@x>",
        "from": frm,
        "to": ["sales@aichain.it"],
        "subject": subject,
    }, text


@pytest.mark.asyncio
async def test_reply_stores_classification_and_stops_sequence(mongo):
    await _seed(mongo)
    data, text = _inbound("Sì, sono interessato. Mandatemi altri dettagli.")
    result = await rs.handle_inbound(data, text=text)

    assert result["ok"] is True
    assert result["classification"] == rs.CLASS_INTERESTED
    assert result["stoppedEnrollments"] == 1

    stored = await mongo["email_replies"].find_one({"emailId": "em-in-1"})
    assert stored["leadId"] == "lead-1"
    assert stored["fromEmail"] == LEAD_EMAIL

    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    assert seq["enrollments"][0]["status"] == "unsubscribed"
    # Nessun opt-out globale per una risposta semplice
    assert await supp.is_suppressed(LEAD_EMAIL) is False


@pytest.mark.asyncio
async def test_out_of_office_pauses_instead_of_stopping(mongo):
    await _seed(mongo)
    data, text = _inbound("Sono fuori ufficio fino al 20.", subject="Automatic reply")
    result = await rs.handle_inbound(data, text=text)

    assert result["classification"] == rs.CLASS_OUT_OF_OFFICE
    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    assert seq["enrollments"][0]["status"] == "paused"


@pytest.mark.asyncio
async def test_opt_out_suppresses_globally_and_notifies(mongo):
    await _seed(mongo)
    data, text = _inbound("Non contattarmi più, per favore.")
    result = await rs.handle_inbound(data, text=text)

    assert result["classification"] == rs.CLASS_OPT_OUT
    assert await supp.is_suppressed(LEAD_EMAIL) is True

    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    assert seq["enrollments"][0]["status"] == "unsubscribed"

    notif = await mongo["notifications"].find_one({"userId": "admin-1"})
    assert notif is not None and "Opt-out" in notif["title"]


@pytest.mark.asyncio
async def test_price_request_hands_off_to_human(mongo):
    await _seed(mongo)
    data, text = _inbound("Interessati: quanto costa e come funziona il contratto?")
    result = await rs.handle_inbound(data, text=text)

    assert result["needsHuman"] is True
    assert result["taskId"]

    task = await mongo["tasks"].find_one({"leadId": "lead-1"})
    assert task is not None
    assert task["status"] == "open"
    assert task["assignedTo"] == "sales-1"

    notif = await mongo["notifications"].find_one({"title": "Risposta che richiede un umano"})
    assert notif is not None


@pytest.mark.asyncio
async def test_unknown_sender_is_stored_without_crash(mongo):
    await _seed(mongo)
    data, text = _inbound("Ok grazie.", frm="estraneo@altro.it")
    result = await rs.handle_inbound(data, text=text)

    assert result["ok"] is True
    assert result["leadId"] is None
    assert result["stoppedEnrollments"] == 0
    stored = await mongo["email_replies"].find_one({"fromEmail": "estraneo@altro.it"})
    assert stored is not None


@pytest.mark.asyncio
async def test_pending_outbox_items_are_cancelled(mongo):
    await _seed(mongo)
    await mongo["email_outbox"].insert_one({
        "_id": "obx-1", "to": LEAD_EMAIL, "status": "pending",
        "enrollmentId": "enr-1", "stepIndex": 2, "deletedAt": None,
    })
    await mongo["email_outbox"].insert_one({
        "_id": "obx-2", "to": LEAD_EMAIL, "status": "pending",
        "enrollmentId": "enr-1", "stepIndex": 3, "deletedAt": None,
    })

    data, text = _inbound("Grazie, non mi serve.")
    await rs.handle_inbound(data, text=text)

    statuses = sorted([
        d["status"] async for d in mongo["email_outbox"].find({"to": LEAD_EMAIL})
    ])
    assert statuses == ["cancelled", "cancelled"]


@pytest.mark.asyncio
async def test_lead_activity_logged(mongo):
    await _seed(mongo)
    data, text = _inbound("Sì, interessato.")
    await rs.handle_inbound(data, text=text)

    activity = await mongo["activities"].find_one({"leadId": "lead-1", "type": "email_reply"})
    assert activity is not None
