import asyncio
import functools
from fastapi import APIRouter, Request, HTTPException
from app.config import settings
from app.tasks import jobs

router = APIRouter()


async def verify_cloud_tasks_request(request: Request) -> None:
    """Verifica OIDC token Cloud Tasks. In DEBUG mode salta la verifica."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(403, "Richiesta non autorizzata")

    if settings.DEBUG:
        return

    token = auth_header[7:]
    try:
        import google.auth.transport.requests
        import google.oauth2.id_token

        transport = google.auth.transport.requests.Request()
        verify_fn = functools.partial(
            google.oauth2.id_token.verify_oauth2_token, token, transport
        )
        claim = await asyncio.get_event_loop().run_in_executor(None, verify_fn)

        expected_sa = f"crm-backend@{settings.FIREBASE_PROJECT_ID}.iam.gserviceaccount.com"
        if claim.get("email") != expected_sa:
            raise ValueError("Service account non autorizzato")
    except Exception:
        raise HTTPException(403, "Token OIDC non valido")


async def _run(request: Request, job_name: str) -> dict:
    """Verifica la firma interna, poi esegue il job condiviso (app.tasks.jobs)."""
    await verify_cloud_tasks_request(request)
    payload = await request.json()
    try:
        return await jobs.JOBS[job_name](payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/recalculate-score")
async def handle_recalculate_score(request: Request):
    return await _run(request, "recalculate-score")


@router.post("/send-welcome-email")
async def handle_send_welcome_email(request: Request):
    return await _run(request, "send-welcome-email")


@router.post("/process-form-submission")
async def handle_process_form_submission(request: Request):
    return await _run(request, "process-form-submission")


@router.post("/email-sequence")
async def handle_email_sequence(request: Request):
    return await _run(request, "email-sequence")


@router.post("/enrich-lead")
async def handle_enrich_lead(request: Request):
    """
    Arricchisce un lead con dati estratti dal web tramite Scrapling.
    Chiamato automaticamente alla creazione del lead (delay 5s) o manualmente
    tramite POST /api/v1/leads/{id}/enrich.
    """
    return await _run(request, "enrich-lead")


@router.post("/notify-sales")
async def handle_notify_sales(request: Request):
    return await _run(request, "notify-sales")


@router.post("/process-due-enrollments")
async def handle_process_due_enrollments(request: Request):
    """Cloud Scheduler / Cloud Tasks tick — invia gli step di sequenza scaduti."""
    return await _run(request, "process-due-enrollments")


@router.post("/monitor-competitors")
async def handle_monitor_competitors(request: Request):
    """Cloud Scheduler tick — scan competitor attivi e notifica le variazioni."""
    return await _run(request, "monitor-competitors")
