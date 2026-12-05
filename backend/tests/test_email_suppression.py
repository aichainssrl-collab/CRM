"""
Controllo F1 al punto di invio: email marketing bloccate per i contatti
in lista "non contattare"; email di servizio sempre consegnate.
Endpoint pubblico di disiscrizione.
"""
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.email_service import send_email_ex, CATEGORY_MARKETING, CATEGORY_SERVICE

client = TestClient(app)


# ── choke point in send_email_ex ─────────────────────────────────


@pytest.mark.asyncio
async def test_marketing_blocked_when_suppressed():
    with patch("app.services.email_service.is_suppressed", new_callable=AsyncMock) as mock_is:
        mock_is.return_value = True
        result = await send_email_ex("mario@example.com", "Oggetto", "<p>ciao</p>",
                                     category=CATEGORY_MARKETING)
        assert result["ok"] is False
        assert result["suppressed"] is True
        mock_is.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_not_blocked_when_suppressed():
    """F1: un opt-out marketing non blocca una fattura o un avviso di servizio."""
    with patch("app.services.email_service.is_suppressed", new_callable=AsyncMock) as mock_is:
        mock_is.return_value = True
        result = await send_email_ex("mario@example.com", "Fattura 1", "<p>pdf</p>",
                                     category=CATEGORY_SERVICE)
        assert result["ok"] is True
        assert result.get("suppressed") is None


@pytest.mark.asyncio
async def test_default_category_is_marketing():
    """Il default controlla la lista: un invio non etichettato è trattato come marketing."""
    with patch("app.services.email_service.is_suppressed", new_callable=AsyncMock) as mock_is:
        mock_is.return_value = True
        result = await send_email_ex("mario@example.com", "Oggetto", "<p>ciao</p>")
        assert result["ok"] is False
        assert result["suppressed"] is True


@pytest.mark.asyncio
async def test_unknown_category_rejected():
    with pytest.raises(ValueError):
        await send_email_ex("mario@example.com", "Oggetto", "<p>ciao</p>", category="promo")


@pytest.mark.asyncio
async def test_marketing_passes_when_not_suppressed():
    with patch("app.services.email_service.is_suppressed", new_callable=AsyncMock) as mock_is, \
         patch("app.services.email_service.is_marketing_suspended", new_callable=AsyncMock, return_value=False), \
         patch("app.services.email_service.check_email", new_callable=AsyncMock, return_value=[]):
        mock_is.return_value = False
        result = await send_email_ex("mario@example.com", "Oggetto", "<p>ciao</p>",
                                     category=CATEGORY_MARKETING)
        assert result["ok"] is True
        assert result["mock"] is True


# ── endpoint pubblico di disiscrizione ───────────────────────────


def test_unsubscribe_invalid_token():
    resp = client.get("/api/v1/public/unsubscribe?token=non-valido")
    assert resp.status_code == 400
    assert "non valido" in resp.text


def test_unsubscribe_valid_token():
    from app.services.suppression_service import build_unsubscribe_url

    url = build_unsubscribe_url("mario@example.com", source="sequence:s1", enrollment_id="e1")
    token = url.split("token=")[1]

    with (
        patch("app.routers.public_unsubscribe.add_suppression", new_callable=AsyncMock) as mock_add,
        patch("app.routers.public_unsubscribe.unsubscribe_enrollment", new_callable=AsyncMock) as mock_unsub,
    ):
        resp = client.get(f"/api/v1/public/unsubscribe?token={token}")

    assert resp.status_code == 200
    assert "Disiscrizione confermata" in resp.text
    mock_add.assert_awaited_once()
    assert mock_add.await_args.args[0] == "mario@example.com"
    mock_unsub.assert_awaited_once_with("s1", "e1")


def test_unsubscribe_token_without_enrollment():
    from app.services.suppression_service import build_unsubscribe_url

    url = build_unsubscribe_url("mario@example.com", source="welcome")
    token = url.split("token=")[1]

    with patch("app.routers.public_unsubscribe.add_suppression", new_callable=AsyncMock) as mock_add:
        resp = client.get(f"/api/v1/public/unsubscribe?token={token}")

    assert resp.status_code == 200
    mock_add.assert_awaited_once()
