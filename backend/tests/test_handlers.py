import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app

client = TestClient(app)

def test_cloud_tasks_auth_required():
    response = client.post("/tasks/handlers/recalculate-score", json={"lead_id": "123"})
    assert response.status_code == 403

def test_cloud_tasks_auth_success():
    with pytest.MonkeyPatch.context() as m:
        # Mock calculation (il job vive in app.tasks.jobs, vedi refactor P13-followup)
        async def mock_calc(*args, **kwargs):
            return 80
        import app.services.scoring_service as scoring
        m.setattr(scoring, "calculate_lead_score", mock_calc)

        with patch.object(settings, "DEBUG", True):
            response = client.post(
                "/tasks/handlers/recalculate-score",
                json={"lead_id": "123"},
                headers={"Authorization": "Bearer fake_token"}
            )
        assert response.status_code == 200
        assert response.json()["score"] == 80
