"""
F2 — Webhook Resend: rimbalzi, reclami, blocco automatico.

- `email.bounced` (Permanent) → email invalida, suppression, invii in coda annullati
- `email.complained` → opt-out immediato (suppression) + notifica admin
- bounce rate oltre soglia → sospensione degli invii marketing + notifica admin
- firma Svix obbligatoria (fail closed), come per il webhook WhatsApp (P6)
"""
import base64
import hashlib
import hmac
import json
import os
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError
from unittest.mock import AsyncMock, patch

from app.main import app
from app.services import bounce_service as bs
from app.services import suppression_service as supp

client = TestClient(app)

TEST_MONGODB_URI = os.getenv("TEST_MONGODB_URI", "mongodb://127.0.0.1:27017")

SECRET_KEY = b"f2-webhook-secret-key"
SECRET = "whsec_" + base64.b64encode(SECRET_KEY).decode()


def _sign(body: bytes, secret: str = SECRET, msg_id: str = "msg_1", ts: str | None = None) -> dict:
    ts = ts or str(int(time.time()))
    key = base64.b64decode(secret.split("whsec_", 1)[1] if "whsec_" in secret else secret)
    signed = f"{msg_id}.{ts}.{body.decode('utf-8')}".encode("utf-8")
    sig = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode("ascii")
    return {"svix-id": msg_id, "svix-timestamp": ts, "svix-signature": f"v1,{sig}"}


def _event(etype: str, to: str, bounce: dict | None = None) -> dict:
    data = {"email_id": "em-1", "to": [to], "subject": "S"}
    if bounce:
        data["bounce"] = bounce
    return {"type": etype, "created_at": "2030-01-01T10:00:00.000Z", "data": data}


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

    name = f"crm-f2-test-{uuid4().hex}"
    database = client_m[name]
    monkeypatch.setattr(bs, "db", database)
    monkeypatch.setattr(supp, "db", database)
    import app.services.notification_service as ns
    monkeypatch.setattr(ns, "db", database)
    yield database
    await client_m.drop_database(name)
    client_m.close()


async def _seed(mongo, email="mario@studio.it"):
    await mongo["leads"].insert_one({
        "_id": "lead-1", "email": email, "firstName": "Mario", "deletedAt": None,
    })
    await mongo["users"].insert_one({
        "_id": "admin-1", "email": "admin@aichain.it", "role": "admin", "isActive": True,
    })
    await mongo["email_sequences"].insert_one({
        "_id": "seq-1", "isActive": True, "deletedAt": None,
        "enrollments": [{
            "id": "enr-1", "leadId": "lead-1", "leadEmail": email,
            "status": "active", "currentStep": 1,
        }],
    })


# ── firma Svix ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_signature_roundtrip():
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    headers = _sign(body)
    assert bs.verify_resend_signature(body, headers, SECRET) is True


@pytest.mark.asyncio
async def test_signature_rejects_tampered_body():
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    headers = _sign(body)
    other = json.dumps(_event("email.bounced", "c@d.it")).encode()
    assert bs.verify_resend_signature(other, headers, SECRET) is False


@pytest.mark.asyncio
async def test_signature_rejects_missing_secret():
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    headers = _sign(body)
    assert bs.verify_resend_signature(body, headers, "") is False


@pytest.mark.asyncio
async def test_signature_rejects_old_timestamp():
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    old = str(int(time.time()) - 3600)
    headers = _sign(body, ts=old)
    assert bs.verify_resend_signature(body, headers, SECRET) is False


# ── webhook endpoint ─────────────────────────────────────────────

def test_webhook_rejects_unsigned():
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    with patch.object(bs, "handle_resend_event", new_callable=AsyncMock) as mock_h:
        resp = client.post("/api/v1/webhooks/resend", content=body)
    assert resp.status_code in (401, 403)
    mock_h.assert_not_called()


def test_webhook_rejects_when_secret_unconfigured():
    """Fail closed: senza RESEND_WEBHOOK_SECRET il webhook resta chiuso."""
    body = json.dumps(_event("email.bounced", "a@b.it")).encode()
    headers = _sign(body)
    with (
        patch.object(bs, "handle_resend_event", new_callable=AsyncMock) as mock_h,
        patch.object(bs.settings, "RESEND_WEBHOOK_SECRET", ""),
    ):
        resp = client.post("/api/v1/webhooks/resend", content=body, headers=headers)
    assert resp.status_code in (401, 403, 503)
    mock_h.assert_not_called()


def test_webhook_accepts_valid_signature():
    body = json.dumps(_event("email.delivered", "a@b.it")).encode()
    headers = _sign(body)
    with (
        patch.object(bs, "handle_resend_event", new_callable=AsyncMock) as mock_h,
        patch.object(bs.settings, "RESEND_WEBHOOK_SECRET", SECRET),
    ):
        mock_h.return_value = {"ok": True, "handled": []}
        resp = client.post("/api/v1/webhooks/resend", content=body, headers=headers)
    assert resp.status_code == 200
    mock_h.assert_awaited_once()


# ── gestione eventi (Mongo reale) ────────────────────────────────

@pytest.mark.asyncio
async def test_permanent_bounce_invalidates_and_stops_queued(mongo):
    await _seed(mongo)
    await bs.handle_resend_event(_event(
        "email.bounced", "mario@studio.it",
        bounce={"type": "Permanent", "subType": "Suppressed", "message": "mailbox unavailable"},
    ))

    # suppression: niente piu invii marketing
    assert await supp.is_suppressed("mario@studio.it") is True
    lead = await mongo["leads"].find_one({"_id": "lead-1"})
    assert lead["emailStatus"] == "invalid"
    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    assert seq["enrollments"][0]["status"] == "paused"
    # evento registrato per il calcolo del bounce rate
    assert await mongo["email_events"].count_documents({"type": "email.bounced"}) == 1


@pytest.mark.asyncio
async def test_temporary_bounce_does_not_suppress(mongo):
    await _seed(mongo)
    await bs.handle_resend_event(_event(
        "email.bounced", "mario@studio.it",
        bounce={"type": "Temporary", "subType": "General", "message": "try later"},
    ))
    assert await supp.is_suppressed("mario@studio.it") is False
    lead = await mongo["leads"].find_one({"_id": "lead-1"})
    assert lead["emailStatus"] == "soft_bounced"


@pytest.mark.asyncio
async def test_complaint_unsubscribes_and_notifies(mongo):
    await _seed(mongo)
    await bs.handle_resend_event(_event("email.complained", "mario@studio.it"))

    assert await supp.is_suppressed("mario@studio.it") is True
    seq = await mongo["email_sequences"].find_one({"_id": "seq-1"})
    assert seq["enrollments"][0]["status"] == "unsubscribed"
    notif = await mongo["notifications"].find_one({})
    assert notif is not None
    assert notif["userId"] == "admin-1"


@pytest.mark.asyncio
async def test_high_bounce_rate_suspends_marketing(mongo):
    await _seed(mongo)
    # 8 rimbalzi su 20 esiti = 40% > 3%, campione >= soglia minima
    for i in range(8):
        await mongo["email_events"].insert_one({
            "_id": f"b{i}", "type": "email.bounced", "email": f"x{i}@y.it",
            "createdAt": datetime.now(timezone.utc),
        })
    for i in range(12):
        await mongo["email_events"].insert_one({
            "_id": f"d{i}", "type": "email.delivered", "email": f"z{i}@y.it",
            "createdAt": datetime.now(timezone.utc),
        })

    result = await bs.check_bounce_rate()

    assert result["suspended"] is True
    assert result["rate"] == 40.0
    assert await bs.is_marketing_suspended() is True
    notif = await mongo["notifications"].find_one({})
    assert notif is not None and "bounce" in (notif["title"] + notif["body"]).lower()


@pytest.mark.asyncio
async def test_small_sample_does_not_suspend(mongo):
    await _seed(mongo)
    await mongo["email_events"].insert_one({
        "_id": "b1", "type": "email.bounced", "email": "x@y.it",
        "createdAt": datetime.now(timezone.utc),
    })
    await mongo["email_events"].insert_one({
        "_id": "d1", "type": "email.delivered", "email": "z@y.it",
        "createdAt": datetime.now(timezone.utc),
    })
    result = await bs.check_bounce_rate()
    assert result["suspended"] is False
    assert await bs.is_marketing_suspended() is False


# ── sospensione al punto di invio ────────────────────────────────

@pytest.mark.asyncio
async def test_suspended_marketing_blocks_sends_but_not_service():
    from app.services.email_service import send_email_ex, CATEGORY_MARKETING, CATEGORY_SERVICE

    with patch("app.services.email_service.is_marketing_suspended", new_callable=AsyncMock, return_value=True), \
         patch("app.services.email_service.is_suppressed", new_callable=AsyncMock, return_value=False):
        marketing = await send_email_ex("a@b.it", "Oggetto", "<p>x</p>", category=CATEGORY_MARKETING)
        service = await send_email_ex("a@b.it", "Fattura", "<p>x</p>", category=CATEGORY_SERVICE)

    assert marketing["ok"] is False
    assert "sospes" in (marketing.get("error") or "").lower()
    assert service["ok"] is True
