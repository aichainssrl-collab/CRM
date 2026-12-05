"""
P6 â€” Il webhook WhatsApp pubblico deve verificare X-Hub-Signature-256.

Problema: il POST pubblico accettava payload non firmati: chiunque poteva
inserire messaggi falsi. La firma Ã¨ HMAC-SHA256 dell'App Secret Meta sul
corpo della richiesta.
"""
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch

from app.config import settings
from app.main import app

client = TestClient(app)

SECRET = "app-secret-di-test"
PAYLOAD = {"phone": "+393331234567", "body": "Salve"}


def _body(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


def _sign(body: bytes, secret: str = SECRET) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _headers(body: bytes, signature: str | None = SECRET, secret: str = SECRET) -> dict:
    headers = {"Content-Type": "application/json"}
    if signature is not None:
        headers["X-Hub-Signature-256"] = (
            _sign(body, secret) if signature == SECRET else signature
        )
    return headers


def _post(body: bytes, headers: dict):
    with patch(
        "app.routers.whatsapp.whatsapp_service.receive_inbound",
        new_callable=AsyncMock,
        return_value={"conversation": {"id": "c1"}, "message": {"id": "m1"}},
    ) as recv:
        resp = client.post("/api/v1/whatsapp/webhook", content=body, headers=headers)
    return resp, recv


def test_rejects_missing_signature():
    body = _body(PAYLOAD)
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", SECRET):
        resp, recv = _post(body, headers={"Content-Type": "application/json"})
    assert resp.status_code in (401, 403)
    recv.assert_not_awaited()


def test_rejects_invalid_signature():
    body = _body(PAYLOAD)
    headers = _headers(body, signature="sha256=" + "0" * 64)
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", SECRET):
        resp, recv = _post(body, headers)
    assert resp.status_code in (401, 403)
    recv.assert_not_awaited()


def test_rejects_tampered_body():
    """La firma vale per il corpo esatto: un corpo modificato non passa."""
    signed = _body(PAYLOAD)
    tampered = _body({"phone": "+393331234567", "body": "altro"})
    headers = _headers(signed)  # firma sul corpo originale
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", SECRET):
        resp, recv = _post(tampered, headers)
    assert resp.status_code in (401, 403)
    recv.assert_not_awaited()


def test_rejects_when_secret_unconfigured():
    """Fail closed: senza App Secret il webhook non accetta messaggi."""
    body = _body(PAYLOAD)
    headers = _headers(body)
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", ""):
        resp, recv = _post(body, headers)
    assert resp.status_code in (401, 403, 503)
    recv.assert_not_awaited()


def test_accepts_valid_signature():
    body = _body(PAYLOAD)
    headers = _headers(body)
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", SECRET):
        resp, recv = _post(body, headers)
    assert resp.status_code == 200
    assert resp.json()["ok"] is True
    recv.assert_awaited_once()


def test_accepts_valid_meta_envelope():
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "393331234567", "id": "wamid.1", "text": {"body": "Buongiorno"}},
    ]}}]}]}
    body = _body(payload)
    headers = _headers(body)
    with patch.object(settings,
                      "WHATSAPP_APP_SECRET", SECRET):
        resp, recv = _post(body, headers)
    assert resp.status_code == 200
    assert recv.call_args.args[1] == "Buongiorno"
