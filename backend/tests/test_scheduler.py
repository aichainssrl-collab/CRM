"""
P13 — Scheduler periodico: lock condiviso su Mongo, esecuzione dei job
(sequenze, promemoria task, promemoria appuntamenti) e stato per l'admin.
"""
import os
from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError

from app.services import scheduler_service as sch
from app.services.db_service import utcnow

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

    name = f"crm-sched-test-{uuid4().hex}"
    database = client[name]
    monkeypatch.setattr(sch, "db", database)
    monkeypatch.setattr(sch.settings, "SCHEDULER_SEQUENCES_INTERVAL", 60)
    monkeypatch.setattr(sch.settings, "SCHEDULER_TASK_REMINDERS_INTERVAL", 60)
    monkeypatch.setattr(sch.settings, "SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL", 60)
    yield database
    await client.drop_database(name)
    client.close()


def _mock_jobs(monkeypatch, **overrides):
    """Sostituisce le fn dei job con AsyncMock; ritorna {job: mock}."""
    mocks = {}
    for job, spec in sch.JOBS.items():
        mock = overrides.get(job) or AsyncMock(return_value={"ok": True})
        monkeypatch.setitem(sch.JOBS, job, {**spec, "fn": mock})
        mocks[job] = mock
    return mocks


@pytest.mark.asyncio
async def test_tick_runs_all_due_jobs(mongo, monkeypatch):
    mocks = _mock_jobs(monkeypatch)
    results = await sch.tick()

    assert all(r["status"] == "ok" for r in results)
    for mock in mocks.values():
        mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_tick_skips_jobs_not_yet_due(mongo, monkeypatch):
    mocks = _mock_jobs(monkeypatch)
    await sch.tick()
    results = await sch.tick()

    assert all(r["status"] == "skipped" for r in results)
    for mock in mocks.values():
        assert mock.await_count == 1


@pytest.mark.asyncio
async def test_job_runs_again_after_interval(mongo, monkeypatch):
    mock = AsyncMock(return_value={"ok": True})
    _mock_jobs(monkeypatch, **{sch.JOB_SEQUENCES: mock})

    assert (await sch.tick())[0]["status"] == "ok"
    # Simula il passare dell'intervallo riportando nextRunAt al passato
    await mongo[sch.COLLECTION].update_one(
        {"_id": sch.JOB_SEQUENCES},
        {"$set": {"nextRunAt": utcnow() - timedelta(seconds=1)}},
    )
    results = await sch.tick()
    by_job = {r["job"]: r for r in results}
    assert by_job[sch.JOB_SEQUENCES]["status"] == "ok"
    assert mock.await_count == 2


@pytest.mark.asyncio
async def test_acquire_job_single_winner(mongo):
    assert await sch.acquire_job("x", 60) is True
    assert await sch.acquire_job("x", 60) is False


@pytest.mark.asyncio
async def test_run_job_now_skips_when_locked_and_force_runs(mongo, monkeypatch):
    mock = AsyncMock(return_value={"ok": True})
    _mock_jobs(monkeypatch, **{sch.JOB_TASK_REMINDERS: mock})

    first = await sch.run_job_now(sch.JOB_TASK_REMINDERS)
    second = await sch.run_job_now(sch.JOB_TASK_REMINDERS)
    forced = await sch.run_job_now(sch.JOB_TASK_REMINDERS, force=True)

    assert first["status"] == "ok"
    assert second["status"] == "skipped"
    assert forced["status"] == "ok"
    assert mock.await_count == 2


@pytest.mark.asyncio
async def test_run_job_now_unknown_job(mongo):
    with pytest.raises(KeyError):
        await sch.run_job_now("nesuno")


@pytest.mark.asyncio
async def test_job_error_is_recorded(mongo, monkeypatch):
    mock = AsyncMock(side_effect=RuntimeError("boom"))
    _mock_jobs(monkeypatch, **{sch.JOB_APPOINTMENT_REMINDERS: mock})

    results = await sch.tick()
    by_job = {r["job"]: r for r in results}
    assert by_job[sch.JOB_APPOINTMENT_REMINDERS]["status"] == "error"

    doc = await mongo[sch.COLLECTION].find_one({"_id": sch.JOB_APPOINTMENT_REMINDERS})
    assert doc["lastStatus"] == "error"
    assert "boom" in doc["lastError"]


@pytest.mark.asyncio
async def test_get_status_lists_all_jobs(mongo):
    status = await sch.get_status()
    names = [j["job"] for j in status]
    assert names == [sch.JOB_SEQUENCES, sch.JOB_TASK_REMINDERS, sch.JOB_APPOINTMENT_REMINDERS]
    assert all(j["interval"] == 60 for j in status)


@pytest.mark.asyncio
async def test_start_respects_enabled_flag(monkeypatch):
    monkeypatch.setattr(sch, "tick", AsyncMock())
    monkeypatch.setattr(sch.settings, "SCHEDULER_ENABLED", False)
    sch.start()
    assert sch._task is None

    monkeypatch.setattr(sch.settings, "SCHEDULER_ENABLED", True)
    monkeypatch.setattr(sch.settings, "SCHEDULER_TICK_SECONDS", 3600)
    try:
        sch.start()
        assert sch._task is not None and not sch._task.done()
    finally:
        await sch.stop()
    assert sch._task is None
