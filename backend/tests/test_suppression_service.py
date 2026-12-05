"""
Test della lista "non contattare" (F1) su un MongoDB reale.

Come per test_email_sequence_service.py: senza MongoDB i test sono saltati;
con CI impostata falliscono.
"""
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.services import suppression_service as svc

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

    name = f"crm-supp-test-{uuid4().hex}"
    database = client[name]
    monkeypatch.setattr(svc, "db", database)
    yield database
    await client.drop_database(name)
    client.close()


# ── normalizzazione e hash ───────────────────────────────────────


def test_normalize_email():
    assert svc.normalize_email("  MARIO@Example.com ") == "mario@example.com"
    assert svc.normalize_email(None) == ""


def test_email_hash_is_case_insensitive():
    assert svc.email_hash("Mario@Example.com") == svc.email_hash(" mario@example.com ")


# ── lista ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_add_and_check_suppression(mongo):
    assert await svc.is_suppressed("mario@example.com") is False
    await svc.add_suppression("MARIO@example.com", reason=svc.REASON_MANUAL, source="crm:u1")
    assert await svc.is_suppressed("mario@example.com") is True
    assert await svc.is_suppressed("altro@example.com") is False


@pytest.mark.asyncio
async def test_add_suppression_is_idempotent(mongo):
    first = await svc.add_suppression("mario@example.com", reason=svc.REASON_UNSUBSCRIBED)
    second = await svc.add_suppression("mario@example.com", reason=svc.REASON_MANUAL)
    assert first["id"] == second["id"]
    assert second["reason"] == svc.REASON_UNSUBSCRIBED  # il primo motivo resta
    assert await mongo["suppression_list"].count_documents({}) == 1


@pytest.mark.asyncio
async def test_gdpr_erasure_keeps_only_hash(mongo):
    """P9: dopo la cancellazione non resta l'email in chiaro, ma l'opt-out vale."""
    await svc.add_suppression(
        "mario@example.com",
        reason=svc.REASON_GDPR_ERASURE,
        source="gdpr",
        keep_email=False,
    )
    assert await svc.is_suppressed("mario@example.com") is True
    doc = await mongo["suppression_list"].find_one({})
    assert doc["email"] is None
    assert doc["emailHash"] == svc.email_hash("mario@example.com")


@pytest.mark.asyncio
async def test_remove_suppression(mongo):
    await svc.add_suppression("mario@example.com")
    assert await svc.remove_suppression("mario@example.com") is True
    assert await svc.is_suppressed("mario@example.com") is False
    assert await svc.remove_suppression("mario@example.com") is False


@pytest.mark.asyncio
async def test_list_suppressions(mongo):
    await svc.add_suppression("a@example.com")
    await svc.add_suppression("b@example.com")
    items = await svc.list_suppressions()
    assert len(items) == 2


# ── token di disiscrizione ───────────────────────────────────────


def test_token_roundtrip():
    token = svc.build_unsubscribe_url("mario@example.com", source="sequence:s1", enrollment_id="e1")
    assert "token=" in token
    raw = token.split("token=")[1]
    payload = svc.verify_unsubscribe_token(raw)
    assert payload["e"] == "mario@example.com"
    assert payload["s"] == "sequence:s1"
    assert payload["enr"] == "e1"


def test_token_tampered_is_rejected():
    raw = svc.build_unsubscribe_url("mario@example.com").split("token=")[1]
    assert svc.verify_unsubscribe_token(raw + "x") is None
    assert svc.verify_unsubscribe_token("") is None
    assert svc.verify_unsubscribe_token("pippo") is None


def test_marketing_footer_contains_link():
    footer = svc.marketing_footer("mario@example.com", source="welcome")
    assert "Disiscriviti" in footer
    assert "unsubscribe?token=" in footer
