"""
P13 — Scheduler periodico in-process.

Gira su un asyncio loop avviato all'avvio dell'app e copre i job che prima
non avevano alcuna pianificazione: step delle sequenze (almeno ogni ora, per
restare entro le 24h della chiave di idempotenza Resend), promemoria task e
promemoria appuntamenti.

Coordinamento tra più istanze: ogni job ha una riga in `scheduler_locks`.
Il tick che riesce a spostare `nextRunAt` in avanti esegue il job; le altre
istanze saltano. Gli handler HTTP interni (`/tasks/handlers/...`) restano
validi per trigger esterni (es. Cloud Scheduler), ma non servono più a far
girare il cruscotto quotidiano.

Collezione: scheduler_locks — `{_id: job, nextRunAt, lastRunAt, lastStatus,
lastResult, lastError, runs}`.
"""
import asyncio
import logging
from datetime import timedelta
from typing import Awaitable, Callable, Optional

from pymongo.errors import DuplicateKeyError

from app.config import settings
from app.services.db_service import db, utcnow

logger = logging.getLogger(__name__)

COLLECTION = "scheduler_locks"

JOB_SEQUENCES = "email_sequences"
JOB_TASK_REMINDERS = "task_reminders"
JOB_APPOINTMENT_REMINDERS = "appointment_reminders"
JOB_SCHEDULED_WORKFLOWS = "scheduled_workflows"


async def _run_sequences() -> dict:
    from app.services.email_sequence_service import process_due_enrollments
    processed = await process_due_enrollments()
    return {"processed": processed}


async def _run_task_reminders() -> dict:
    from app.services.task_reminder_service import send_due_task_reminders
    return await send_due_task_reminders()


async def _run_appointment_reminders() -> dict:
    from app.services.appointment_reminder_service import send_due_appointment_reminders
    return await send_due_appointment_reminders()


async def _run_scheduled_workflows() -> dict:
    from app.services.workflow_service import run_scheduled_workflows
    results = await run_scheduled_workflows()
    return {"executed": len(results), "results": results}


# interval_key = nome della variabile su settings (secondi)
JOBS: dict[str, dict] = {
    JOB_SEQUENCES: {"fn": _run_sequences, "interval_key": "SCHEDULER_SEQUENCES_INTERVAL"},
    JOB_TASK_REMINDERS: {"fn": _run_task_reminders, "interval_key": "SCHEDULER_TASK_REMINDERS_INTERVAL"},
    JOB_APPOINTMENT_REMINDERS: {"fn": _run_appointment_reminders, "interval_key": "SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL"},
    JOB_SCHEDULED_WORKFLOWS: {"fn": _run_scheduled_workflows, "interval_key": "SCHEDULER_WORKFLOWS_INTERVAL"},
}


def interval_for(job: str) -> int:
    spec = JOBS[job]
    return max(1, int(getattr(settings, spec["interval_key"])))


async def acquire_job(job: str, interval: int) -> bool:
    """
    Prenota la prossima esecuzione del job. Ritorna True solo a chi la
    eseguirà: se `nextRunAt` è ancora in futuro (o un'altra istanza l'ha
    appena spostato) ritorna False.
    """
    now = utcnow()
    try:
        await db[COLLECTION].find_one_and_update(
            {"_id": job, "$or": [{"nextRunAt": {"$lte": now}}, {"nextRunAt": None}]},
            {
                "$set": {"nextRunAt": now + timedelta(seconds=interval), "updatedAt": now},
                "$setOnInsert": {"createdAt": now, "runs": 0},
            },
            upsert=True,
            return_document=True,
        )
        return True
    except DuplicateKeyError:
        # Il documento esiste ma nextRunAt è in futuro: un'altra istanza lo ha
        # appena aggiornato (oppure il job non è ancora dovuto).
        return False


async def _record(job: str, *, ok: bool, result: Optional[dict] = None, error: str = "") -> None:
    now = utcnow()
    await db[COLLECTION].update_one(
        {"_id": job},
        {"$set": {
            "lastRunAt": now,
            "lastStatus": "ok" if ok else "error",
            "lastResult": result,
            "lastError": error or None,
        }, "$inc": {"runs": 1}},
    )


async def run_job_now(job: str, *, force: bool = False) -> dict:
    """
    Esegue un job subito (trigger manuale/endpoint admin).
    Con force=False passa comunque dal lock; con force=True lo ignora.
    """
    if job not in JOBS:
        raise KeyError(job)
    if not force and not await acquire_job(job, interval_for(job)):
        return {"job": job, "status": "skipped"}
    return await _execute(job)


async def _execute(job: str) -> dict:
    fn: Callable[[], Awaitable[dict]] = JOBS[job]["fn"]
    try:
        result = await fn()
        await _record(job, ok=True, result=result)
        return {"job": job, "status": "ok", "result": result}
    except Exception as exc:
        logger.exception("[SCHEDULER] job %s fallito", job)
        await _record(job, ok=False, error=str(exc))
        return {"job": job, "status": "error", "error": str(exc)}


async def tick() -> list[dict]:
    """Un giro: prova a eseguire i job scaduti."""
    results = []
    for job in JOBS:
        if not await acquire_job(job, interval_for(job)):
            results.append({"job": job, "status": "skipped"})
            continue
        results.append(await _execute(job))
    return results


async def get_status() -> list[dict]:
    """Stato dei job per l'admin (legge le righe di lock)."""
    out = []
    for job, spec in JOBS.items():
        doc = await db[COLLECTION].find_one({"_id": job}) or {}
        out.append({
            "job": job,
            "interval": interval_for(job),
            "nextRunAt": doc.get("nextRunAt"),
            "lastRunAt": doc.get("lastRunAt"),
            "lastStatus": doc.get("lastStatus"),
            "lastResult": doc.get("lastResult"),
            "lastError": doc.get("lastError"),
            "runs": doc.get("runs", 0),
        })
    return out


# ── Loop di background ─────────────────────────────────────────

_task: Optional[asyncio.Task] = None


async def _loop() -> None:
    while True:
        try:
            await tick()
        except Exception:
            logger.exception("[SCHEDULER] tick fallito")
        await asyncio.sleep(max(5, int(settings.SCHEDULER_TICK_SECONDS)))


def start() -> None:
    global _task
    if not settings.SCHEDULER_ENABLED:
        logger.info("[SCHEDULER] disattivato (SCHEDULER_ENABLED=false)")
        return
    if _task is not None and not _task.done():
        return
    _task = asyncio.create_task(_loop())
    logger.info(
        "[SCHEDULER] avviato — tick %ss, sequenze %ss, task %ss, appuntamenti %ss",
        settings.SCHEDULER_TICK_SECONDS,
        settings.SCHEDULER_SEQUENCES_INTERVAL,
        settings.SCHEDULER_TASK_REMINDERS_INTERVAL,
        settings.SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL,
    )


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None
        logger.info("[SCHEDULER] fermato")
