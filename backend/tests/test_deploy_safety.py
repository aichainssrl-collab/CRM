"""
P5 — Il deploy non deve poter riattivare DEBUG né perdere le variabili d'ambiente.

Problema: `gcloud run services update --set-env-vars` sostituisce tutte le
variabili non incluse nel comando; un passaggio successivo può quindi
eliminare `DEBUG=false`. Il default di DEBUG era `True`, e con DEBUG attivo
gli handler interni accettano qualunque token Bearer.
"""
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_FILES = ("cloudbuild.yaml", "cloudbuild-frontend.yaml", "scripts/deploy.sh")


def test_debug_default_is_false():
    """Il default deve essere sicuro: senza configurazione, DEBUG resta disattivo."""
    from app.config import Settings
    assert Settings.model_fields["DEBUG"].default is False


def test_deploy_scripts_never_replace_env_vars():
    """--set-env-vars azzera le variabili non incluse: deve sparire da ogni script di deploy."""
    for rel in DEPLOY_FILES:
        path = REPO_ROOT / rel
        if not path.exists():
            pytest.skip(f"{rel} non accessibile da questo ambiente")
        content = path.read_text(encoding="utf-8")
        assert "--set-env-vars" not in content, (
            f"{rel} usa ancora --set-env-vars: può eliminare DEBUG=false e le altre variabili"
        )


def test_deploy_scripts_check_config_after_deploy():
    """Dopo il deploy serve un controllo esplicito della configurazione."""
    for rel in ("cloudbuild.yaml", "scripts/deploy.sh"):
        path = REPO_ROOT / rel
        if not path.exists():
            pytest.skip(f"{rel} non accessibile da questo ambiente")
        content = path.read_text(encoding="utf-8")
        assert "DEBUG=true" in content, (
            f"{rel} non verifica che DEBUG non sia attivo dopo il deploy"
        )


def test_handlers_reject_fake_bearer_when_debug_is_off():
    """P5: senza DEBUG un Bearer qualunque non deve aprire gli handler interni."""
    with patch("app.tasks.handlers.settings") as mock_settings:
        mock_settings.DEBUG = False
        mock_settings.FIREBASE_PROJECT_ID = "aichain-crm-dev"
        resp = client.post(
            "/tasks/handlers/recalculate-score",
            json={"lead_id": "x"},
            headers={"Authorization": "Bearer qualunque-cosa"},
        )
    assert resp.status_code == 403


def test_deploy_scripts_pass_apollo_and_llm_keys():
    """P14: i deploy devono passare al backend APOLLO_API_KEY e le chiavi LLM."""
    import re
    secrets = ("APOLLO_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")
    for rel in ("cloudbuild.yaml", "scripts/deploy.sh"):
        path = REPO_ROOT / rel
        if not path.exists():
            pytest.skip(f"{rel} non accessibile da questo ambiente")
        content = path.read_text(encoding="utf-8")
        for name in secrets:
            # Il valore viene da Secret Manager (mappatura nome-secret:latest)
            assert re.search(r"--set-secrets=[^\s]*" + name + r"=[a-z0-9-]+:latest", content), (
                f"{rel} non passa {name} al backend da Secret Manager (P14)"
            )


def test_setup_gcp_creates_apollo_and_llm_secret_placeholders():
    """P14: setup-gcp deve creare i placeholder dei nuovi secret."""
    path = REPO_ROOT / "scripts/setup-gcp.sh"
    if not path.exists():
        pytest.skip("setup-gcp.sh non accessibile da questo ambiente")
    content = path.read_text(encoding="utf-8")
    for secret_id in ("apollo-api-key", "openai-api-key", "anthropic-api-key", "gemini-api-key"):
        assert f'create_secret_placeholder "{secret_id}"' in content, (
            f"setup-gcp.sh non crea il secret '{secret_id}' (P14)"
        )
