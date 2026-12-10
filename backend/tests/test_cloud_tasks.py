"""
enqueue_task non deve mai far fallire una richiesta di salvataggio.

Senza client Cloud Tasks il job viene eseguito in-process (fallback locale,
P13-followup): stessa semantica fire-and-forget della coda.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.tasks import jobs
from app.utils import cloud_tasks


@pytest.mark.asyncio
async def test_enqueue_task_returns_true_without_client():
    mock_fn = AsyncMock(return_value={"success": True})
    with (
        patch.object(cloud_tasks, "tasks_client", None),
        patch.dict(jobs.JOBS, {"recalculate-score": mock_fn}),
    ):
        assert await cloud_tasks.enqueue_task("recalculate-score", {"lead_id": "x"}) is True
        await cloud_tasks.drain_local_tasks()
    mock_fn.assert_awaited_once_with({"lead_id": "x"})


@pytest.mark.asyncio
async def test_enqueue_task_local_runs_after_delay():
    mock_fn = AsyncMock(return_value={"success": True})
    with (
        patch.object(cloud_tasks, "tasks_client", None),
        patch.dict(jobs.JOBS, {"enrich-lead": mock_fn}),
    ):
        assert await cloud_tasks.enqueue_task("enrich-lead", {"lead_id": "y"}, delay_seconds=0) is True
        await cloud_tasks.drain_local_tasks()
    mock_fn.assert_awaited_once()


@pytest.mark.asyncio
async def test_enqueue_task_local_swallows_job_errors():
    mock_fn = AsyncMock(side_effect=RuntimeError("boom"))
    with (
        patch.object(cloud_tasks, "tasks_client", None),
        patch.dict(jobs.JOBS, {"notify-sales": mock_fn}),
    ):
        assert await cloud_tasks.enqueue_task("notify-sales", {"lead_id": "z"}) is True
        await cloud_tasks.drain_local_tasks()
    mock_fn.assert_awaited_once()


@pytest.mark.asyncio
async def test_enqueue_task_local_unknown_job_is_a_noop():
    with patch.object(cloud_tasks, "tasks_client", None):
        assert await cloud_tasks.enqueue_task("nesuno", {}) is True
        await cloud_tasks.drain_local_tasks()


@pytest.mark.asyncio
async def test_enqueue_task_swallows_create_task_errors():
    mock_client = MagicMock()
    mock_client.queue_path.return_value = "projects/p/locations/l/queues/q"
    mock_client.create_task = AsyncMock(side_effect=RuntimeError("queue missing"))

    with patch.object(cloud_tasks, "tasks_client", mock_client):
        ok = await cloud_tasks.enqueue_task("recalculate-score", {"lead_id": "x"})

    assert ok is False


@pytest.mark.asyncio
async def test_enqueue_task_success_returns_true():
    mock_client = MagicMock()
    mock_client.queue_path.return_value = "projects/p/locations/l/queues/q"
    mock_client.create_task = AsyncMock(return_value={})

    with patch.object(cloud_tasks, "tasks_client", mock_client):
        ok = await cloud_tasks.enqueue_task("enrich-lead", {"lead_id": "x"}, delay_seconds=5)

    assert ok is True
    mock_client.create_task.assert_awaited_once()


def test_jobs_cover_all_handler_names():
    """I nomi usati dai call site e dagli URL /tasks/handlers/ devono esistere."""
    expected = {
        "recalculate-score", "send-welcome-email", "process-form-submission",
        "email-sequence", "enrich-lead", "notify-sales",
        "process-due-enrollments", "monitor-competitors",
    }
    assert set(jobs.JOBS.keys()) == expected
