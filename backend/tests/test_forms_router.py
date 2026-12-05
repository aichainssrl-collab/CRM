import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch
from app.main import app

client = TestClient(app)

def test_submit_playbook_no_consent():
    response = client.post("/api/v1/forms/playbook", json={
        "email": "test@test.com",
        "firstName": "Test",
        "consent_given": False,
        "consent_text": "I do not consent"
    })
    
    assert response.status_code == 422
    assert "Consenso GDPR obbligatorio" in response.json()["detail"]

def test_submit_playbook_success():
    with patch("app.routers.forms.LeadService.create_or_update_from_form", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = {"id": "lead_123"}
        with patch("app.routers.forms.log_consent", new_callable=AsyncMock) as mock_log:
            with patch("app.routers.forms.enqueue_task", new_callable=AsyncMock) as mock_enqueue:
                
                response = client.post("/api/v1/forms/playbook", json={
                    "email": "test@test.com",
                    "firstName": "Test",
                    "consent_given": True,
                    "consent_text": "Acconsento al trattamento dei miei dati personali in accordo con la Privacy Policy per ricevere comunicazioni di marketing e il materiale richiesto."
                })
                
                assert response.status_code == 201
                assert response.json()["success"] is True
                assert "download_url" in response.json()
                
                mock_create.assert_called_once()
                mock_log.assert_called_once()
                assert mock_enqueue.call_count == 2

def test_submit_contact_success():
    with patch("app.routers.forms.LeadService.create_or_update_from_form", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = {"id": "lead_123"}
        with patch("app.routers.forms.log_consent", new_callable=AsyncMock) as mock_log:
            with patch("app.routers.forms.enqueue_task", new_callable=AsyncMock) as mock_enqueue:
                with patch("app.routers.forms.send_sales_notification", new_callable=AsyncMock) as mock_send:
                    response = client.post("/api/v1/forms/contact", json={
                        "email": "test@test.com",
                        "firstName": "Test",
                        "lastName": "User",
                        "message": "Hello",
                        "consent_given": True,
                        "consent_text": "I consent"
                    })
                    
                    assert response.status_code == 201
                    assert response.json()["success"] is True
                    
                    mock_create.assert_called_once()
                    mock_log.assert_called_once()
                    mock_enqueue.assert_called_once()
                    mock_send.assert_called_once()


# ── P10: coerenza tra testo del consenso mostrato, salvato e finalit ──

PLAYBOOK_CONSENT_TEXT = (
    "Acconsento al trattamento dei miei dati personali in accordo con la "
    "Privacy Policy per ricevere comunicazioni di marketing e il materiale richiesto."
)


def test_playbook_consent_text_must_match_marketing_purpose():
    """P10: la finalit registrata marketing richiede un testo che menzioni il marketing."""
    with patch("app.routers.forms.LeadService.create_or_update_from_form", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = {"id": "lead_123"}
        with patch("app.routers.forms.log_consent", new_callable=AsyncMock) as mock_log:
            with patch("app.routers.forms.enqueue_task", new_callable=AsyncMock):
                response = client.post("/api/v1/forms/playbook", json={
                    "email": "test@test.com",
                    "firstName": "Test",
                    "consent_given": True,
                    # vecchio testo salvato: solo playbook, nessun marketing
                    "consent_text": "Acconsento al trattamento dei miei dati personali per ricevere il playbook.",
                })

    assert response.status_code == 422, (
        "P10: accettato un consenso il cui testo non corrisponde alla finalit marketing"
    )
    mock_log.assert_not_called()


def test_playbook_consent_saved_verbatim_as_shown():
    """Il testo salvato deve essere esattamente quello mostrato all'utente."""
    with patch("app.routers.forms.LeadService.create_or_update_from_form", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = {"id": "lead_123"}
        with patch("app.routers.forms.log_consent", new_callable=AsyncMock) as mock_log:
            with patch("app.routers.forms.enqueue_task", new_callable=AsyncMock):
                response = client.post("/api/v1/forms/playbook", json={
                    "email": "test@test.com",
                    "firstName": "Test",
                    "consent_given": True,
                    "consent_text": PLAYBOOK_CONSENT_TEXT,
                })

    assert response.status_code == 201
    args = mock_log.call_args.args
    assert args[3] == PLAYBOOK_CONSENT_TEXT  # consent_text verbatim
    assert args[2] == "marketing"            # finalit coerente col testo


# ── P18: form booking e assessment devono avere endpoint funzionanti ──

def _form_patches(lead_id="lead_p18"):
    from contextlib import ExitStack, contextmanager

    @contextmanager
    def _cm():
        with ExitStack() as stack:
            mock_create = stack.enter_context(
                patch("app.routers.forms.LeadService.create_or_update_from_form", new_callable=AsyncMock)
            )
            mock_create.return_value = {"id": lead_id, "email": "x@y.it"}
            mock_log = stack.enter_context(patch("app.routers.forms.log_consent", new_callable=AsyncMock))
            stack.enter_context(patch("app.routers.forms.enqueue_task", new_callable=AsyncMock))
            stack.enter_context(patch("app.routers.forms.send_sales_notification", new_callable=AsyncMock))
            yield stack, mock_create, mock_log

    return _cm()


def test_assessment_form_endpoint_creates_lead():
    """P18: POST /api/v1/forms/assessment deve esistere e registrare il lead."""
    with _form_patches() as (stack, mock_create, mock_log):
        resp = client.post("/api/v1/forms/assessment", json={
            "firstName": "Mario",
            "lastName": "Rossi",
            "companyName": "Acme",
            "email": "mario@acme.it",
            "industry": "Manifatturiero",
            "aiMaturity": "exploring",
            "painPoints": "Automazione",
            "consent_given": True,
            "consent_text": "Acconsento al trattamento dei miei dati personali per ricevere il report di valutazione.",
        })

    assert resp.status_code == 201, f"P18: endpoint assessment non funzionante ({resp.status_code})"
    assert resp.json()["success"] is True
    mock_create.assert_awaited_once()
    assert mock_log.call_args.args[2] == "service_communication"


def test_assessment_form_requires_consent():
    with _form_patches() as (stack, mock_create, mock_log):
        resp = client.post("/api/v1/forms/assessment", json={
            "email": "mario@acme.it",
            "firstName": "Mario",
            "lastName": "Rossi",
            "consent_given": False,
            "consent_text": "x",
        })
    assert resp.status_code == 422
    mock_create.assert_not_awaited()


def test_booking_form_endpoint_books_a_slot():
    """P18: POST /api/v1/forms/booking deve esistere e prenotare uno slot."""
    with _form_patches() as (stack, mock_create, mock_log):
        mock_find = stack.enter_context(
            patch("app.routers.forms.find_available_slot", new_callable=AsyncMock)
        )
        mock_find.return_value = {"id": "slot-1", "startTime": "2030-01-15T09:00:00Z"}
        mock_book = stack.enter_context(
            patch("app.routers.forms.create_booking", new_callable=AsyncMock)
        )
        mock_book.return_value = {"id": "b1", "status": "confirmed"}

        resp = client.post("/api/v1/forms/booking", json={
            "firstName": "Mario",
            "lastName": "Rossi",
            "companyName": "Acme",
            "email": "mario@acme.it",
            "preferredDate": "2030-01-15",
            "preferredTime": "morning",
            "consent_given": True,
            "consent_text": "Acconsento al trattamento dei miei dati personali per gestire la prenotazione.",
        })

    assert resp.status_code == 201, f"P18: endpoint booking non funzionante ({resp.status_code})"
    assert resp.json()["success"] is True
    assert resp.json()["bookingId"] == "b1"
    mock_book.assert_awaited_once()


def test_booking_form_without_slot_returns_409():
    with _form_patches() as (stack, mock_create, mock_log):
        mock_find = stack.enter_context(
            patch("app.routers.forms.find_available_slot", new_callable=AsyncMock)
        )
        mock_find.return_value = None
        mock_book = stack.enter_context(
            patch("app.routers.forms.create_booking", new_callable=AsyncMock)
        )
        resp = client.post("/api/v1/forms/booking", json={
            "firstName": "Mario",
            "lastName": "Rossi",
            "email": "mario@acme.it",
            "preferredDate": "2030-01-15",
            "preferredTime": "morning",
            "consent_given": True,
            "consent_text": "Acconsento al trattamento dei miei dati personali per gestire la prenotazione.",
        })
    assert resp.status_code == 409
    mock_book.assert_not_awaited()
    mock_create.assert_not_awaited()


def test_booking_form_requires_consent():
    with _form_patches() as (stack, mock_create, mock_log):
        resp = client.post("/api/v1/forms/booking", json={
            "firstName": "Mario",
            "lastName": "Rossi",
            "email": "mario@acme.it",
            "preferredDate": "2030-01-15",
            "preferredTime": "morning",
            "consent_given": False,
            "consent_text": "x",
        })
    assert resp.status_code == 422
