import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from app.services.gdpr_service import log_consent, gdpr_erase


@pytest.mark.asyncio
async def test_log_consent():
    with patch("app.services.gdpr_service.db") as mock_db:
        mock_col = AsyncMock()
        mock_db.__getitem__ = MagicMock(return_value=mock_col)
        mock_col.insert_one = AsyncMock()

        lead_id = "lead_123"
        action = "granted"
        purpose = "marketing"
        consent_text = "Accetto marketing"
        ip = "127.0.0.1"

        consent_id = await log_consent(lead_id, action, purpose, consent_text, ip)

        assert consent_id is not None
        mock_col.insert_one.assert_called_once()
        insert_payload = mock_col.insert_one.call_args[0][0]
        assert insert_payload["leadId"] == lead_id
        assert insert_payload["dataHash"] is not None


@pytest.mark.asyncio
async def test_log_consent_records_granted_by():
    with patch("app.services.gdpr_service.db") as mock_db:
        mock_col = AsyncMock()
        mock_db.__getitem__ = MagicMock(return_value=mock_col)
        mock_col.insert_one = AsyncMock()

        await log_consent(
            "lead_1", "deletion_completed", "all", "Art.17", "system",
            policy_version="GDPR Art.17", granted_by="admin_1",
        )
        insert_payload = mock_col.insert_one.call_args[0][0]
        assert insert_payload["grantedBy"] == "admin_1"


@pytest.mark.asyncio
async def test_gdpr_erase_anonymizes_lead_and_keeps_document():
    class _EmptyCursor:
        def __aiter__(self):
            return self
        async def __anext__(self):
            raise StopAsyncIteration

    def _make_col():
        col = AsyncMock()
        col.find_one = AsyncMock(return_value=None)
        col.find = MagicMock(return_value=_EmptyCursor())
        col.update_one = AsyncMock()
        col.update_many = AsyncMock()
        return col

    mock_leads = _make_col()
    mock_leads.find_one = AsyncMock(return_value={
        "_id": "lead_123",
        "email": "mario@example.com",
        "firstName": "Mario",
        "lastName": "Rossi",
    })

    mock_db = MagicMock()
    mock_db.__getitem__.side_effect = lambda name: mock_leads if name == "leads" else _make_col()

    with (
        patch("app.services.gdpr_service.db", mock_db),
        patch("app.services.gdpr_service.add_suppression", new_callable=AsyncMock) as mock_supp,
        patch("app.services.gdpr_service.log_consent", new_callable=AsyncMock) as mock_log,
        patch("app.services.gdpr_service._update_many", new_callable=AsyncMock),
        patch("app.services.gdpr_service._redact_many", new_callable=AsyncMock),
    ):
        await gdpr_erase("lead_123", "admin_1")

    update_payload = mock_leads.update_one.call_args[0][1]["$set"]
    assert update_payload["firstName"] == "CANCELLATO"
    assert "deleted.invalid" in update_payload["email"]

    # Conservazione minima: solo hash dell'email, niente indirizzo in chiaro
    mock_supp.assert_awaited_once()
    assert mock_supp.await_args.kwargs["keep_email"] is False
    assert mock_supp.await_args.args[0] == "mario@example.com"

    mock_log.assert_called_once()
    assert mock_log.await_args.kwargs["granted_by"] == "admin_1"
