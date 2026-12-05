"""
P8 — La conferma delle azioni sensibili dell'agente deve arrivare da un'azione
umana verificata dal server, mai dagli argomenti forniti dal modello.

Problema: `confirm=true` negli argomenti del tool-call saltava l'approvazione
HITL. Per `send_whatsapp` il parametro era persino obbligatorio nello schema
dato al modello, che poteva quindi auto-approvarsi.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.deps import require_sales, UserRecord
from app.services import agent_governance as gov
from app.services import crm_agent_service

client = TestClient(app)
_USER = UserRecord(uid="u1", role="admin", email="u1@test.com")


@pytest.fixture(autouse=True)
def override_auth():
    app.dependency_overrides[require_sales] = lambda: _USER
    yield
    app.dependency_overrides.pop(require_sales, None)


@pytest.fixture(autouse=True)
def _isolate_db():
    with patch("app.services.crm_agent_service.db") as mock_db:
        mock_db.__getitem__ = MagicMock(return_value=MagicMock())
        mock_db["leads"].find_one = AsyncMock(return_value=None)
        mock_db["deals"].find_one = AsyncMock(return_value=None)
        yield mock_db


def _guardrails_ok():
    return patch.object(
        gov, "check_business_guardrails",
        new_callable=AsyncMock, return_value=(True, ""),
    )


# ── Il modello non può auto-approvarsi ────────────────────────────

@pytest.mark.asyncio
async def test_model_cannot_self_confirm_send_email():
    """P8: confirm=true negli argomenti del modello non deve saltare l'approvazione."""
    with (
        _guardrails_ok(),
        patch.object(gov, "create_approval", new_callable=AsyncMock) as mock_appr,
        patch("app.services.email_service.send_email_ex", new_callable=AsyncMock) as mock_send,
        patch.object(gov, "record_action", new_callable=AsyncMock),
    ):
        mock_appr.return_value = {"id": "appr1", "tool": "send_email", "reason": "x", "status": "pending"}
        res = await crm_agent_service.run_tool(
            "send_email",
            {"toEmail": "a@b.it", "subject": "S", "body": "B", "confirm": True},
            "u1", user_role="admin",
        )

    assert res.get("approvalRequired") is True, "il modello si è auto-approvato (P8)"
    mock_send.assert_not_awaited()
    mock_appr.assert_awaited_once()


@pytest.mark.asyncio
async def test_model_cannot_self_confirm_send_whatsapp():
    """P8: per send_whatsapp il modello era obbligato a passare confirm=true."""
    with (
        _guardrails_ok(),
        patch.object(gov, "create_approval", new_callable=AsyncMock) as mock_appr,
        patch("app.services.whatsapp_service.send_message", new_callable=AsyncMock) as mock_send,
    ):
        mock_appr.return_value = {"id": "appr2", "tool": "send_whatsapp", "reason": "x", "status": "pending"}
        res = await crm_agent_service.run_tool(
            "send_whatsapp",
            {"conversationId": "c1", "body": "Ciao", "confirm": True},
            "u1", user_role="admin",
        )

    assert res.get("approvalRequired") is True, "il modello si è auto-approvato (P8)"
    mock_send.assert_not_awaited()


@pytest.mark.asyncio
async def test_model_cannot_self_confirm_delete_lead():
    with (
        _guardrails_ok(),
        patch.object(gov, "create_approval", new_callable=AsyncMock) as mock_appr,
    ):
        mock_appr.return_value = {"id": "appr3", "tool": "delete_lead", "reason": "x", "status": "pending"}
        res = await crm_agent_service.run_tool(
            "delete_lead",
            {"email": "x@y.it", "confirm": True},
            "u1", user_role="admin",
        )

    assert res.get("approvalRequired") is True, "il modello si è auto-approvato (P8)"


@pytest.mark.asyncio
async def test_requires_approval_ignores_args_confirm():
    """La decisione non deve dipendere dal flag confirm negli argomenti."""
    assert gov.requires_approval("send_email", {"confirm": True}, "") is True
    assert gov.requires_approval("send_whatsapp", {"confirm": True}, "") is True
    assert gov.requires_approval("delete_lead", {"confirm": True}, "") is True
    assert gov.requires_approval("send_email", {}, "") is True


def test_tool_schemas_do_not_ask_the_model_to_confirm():
    """Lo schema dato al modello non deve proporre confirm (lo avrebbe invitato a impostarlo)."""
    for tool in crm_agent_service.TOOLS:
        if tool.get("type") != "function":
            continue
        fn = tool["function"]
        if fn["name"] in ("send_whatsapp", "delete_lead", "delete_deal"):
            props = fn["parameters"].get("properties", {})
            assert "confirm" not in props, f"{fn['name']} espone ancora confirm al modello"
            assert "confirm" not in fn["parameters"].get("required", [])


# ── La conferma umana verificata dal server esegue l'azione ──────

def test_human_approval_flow_executes_action():
    """Il flusso approvazioni (azione umana su endpoint autenticato) deve eseguire."""
    with (
        _guardrails_ok(),
        patch("app.services.agent_governance.resolve_approval", new_callable=AsyncMock) as mock_res,
        patch("app.services.email_service.send_email_ex", new_callable=AsyncMock) as mock_send,
        patch.object(gov, "record_action", new_callable=AsyncMock),
    ):
        mock_res.return_value = {
            "tool": "send_email",
            "args": {"toEmail": "a@b.it", "subject": "S", "body": "B"},
            "userId": "u1",
            "status": "approved",
        }
        mock_send.return_value = {"ok": True, "id": "em1", "mock": True, "error": None, "from": "f"}
        resp = client.post(
            "/api/v1/agent/approvals/appr1/decision",
            json={"approve": True},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["status"] == "approved"
    mock_send.assert_awaited_once()


def test_direct_tool_call_creates_approval_not_send():
    """Anche la chiamata diretta a /tools/{name} non deve eseguire senza approvazione."""
    with (
        _guardrails_ok(),
        patch.object(gov, "create_approval", new_callable=AsyncMock) as mock_appr,
        patch("app.services.email_service.send_email_ex", new_callable=AsyncMock) as mock_send,
    ):
        mock_appr.return_value = {"id": "appr9", "tool": "send_email", "reason": "x", "status": "pending"}
        resp = client.post(
            "/api/v1/agent/tools/send_email",
            json={"args": {"toEmail": "a@b.it", "subject": "S", "body": "B", "confirm": True}},
        )

    data = resp.json()
    assert data.get("approvalRequired") is True
    mock_send.assert_not_awaited()
