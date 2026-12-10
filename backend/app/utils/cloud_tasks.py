import asyncio
import json
import logging
from typing import Set

from google.cloud import tasks_v2
from app.config import settings

logger = logging.getLogger(__name__)

tasks_client = None
try:
    tasks_client = tasks_v2.CloudTasksAsyncClient()
except Exception:
    pass

# Job locali in corso: tiene i riferimenti vivi fino al completamento.
_local_tasks: Set["asyncio.Task"] = set()


async def enqueue_task(task_name: str, payload: dict, delay_seconds: int = 0) -> bool:
    """
    Crea un task su Cloud Tasks. Non lancia mai: i job in background
    non devono far fallire la risposta di salvataggio al client.
    Ritorna True se accodato (o eseguito in locale), False se il fallimento.

    Senza client Cloud Tasks il job viene eseguito in-process con la stessa
    semantica fire-and-forget (fallback locale): l'alternativa era un no-op
    silenzioso che lasciava scoperti score, welcome email e arricchimento.
    """
    if not tasks_client:
        _run_local(task_name, payload, delay_seconds)
        return True

    try:
        parent = tasks_client.queue_path(
            settings.FIREBASE_PROJECT_ID,
            settings.GCP_LOCATION,
            settings.CLOUD_TASKS_QUEUE,
        )

        task = {
            "http_request": {
                "http_method": tasks_v2.HttpMethod.POST,
                "url": f"{settings.BACKEND_INTERNAL_URL}/tasks/handlers/{task_name}",
                "headers": {"Content-Type": "application/json"},
                "body": json.dumps(payload).encode(),
                "oidc_token": {
                    "service_account_email": f"crm-backend@{settings.FIREBASE_PROJECT_ID}.iam.gserviceaccount.com",
                },
            }
        }

        if delay_seconds > 0:
            from google.protobuf.timestamp_pb2 import Timestamp
            from datetime import datetime, timezone, timedelta
            schedule_time = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
            ts = Timestamp()
            ts.FromDatetime(schedule_time)
            task["schedule_time"] = ts

        await tasks_client.create_task(parent=parent, task=task)
        return True
    except Exception:
        logger.warning("enqueue_task(%s) failed", task_name, exc_info=True)
        return False


def _run_local(task_name: str, payload: dict, delay_seconds: int) -> None:
    """Esecuzione in-process del job, stessa semantica fire-and-forget della coda."""
    async def _runner() -> None:
        try:
            if delay_seconds > 0:
                await asyncio.sleep(delay_seconds)
            from app.tasks import jobs
            fn = jobs.JOBS.get(task_name)
            if fn is None:
                logger.warning("[LOCAL TASK] job sconosciuto: %s", task_name)
                return
            result = await fn(payload)
            logger.info("[LOCAL TASK] %s completato: %s", task_name, result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("[LOCAL TASK] %s fallito", task_name)

    task = asyncio.create_task(_runner())
    _local_tasks.add(task)
    task.add_done_callback(_local_tasks.discard)


async def drain_local_tasks() -> None:
    """Attende il completamento dei job locali in corso (utile nei test)."""
    while _local_tasks:
        await asyncio.gather(*list(_local_tasks), return_exceptions=True)
