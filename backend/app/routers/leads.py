import logging

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from typing import Optional
from app.deps import require_sales, UserRecord
from app.schemas.lead import LeadCreate, LeadUpdate, LeadStageUpdate
from app.services.lead_service import LeadService
from app.utils.cloud_tasks import enqueue_task

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/")
@router.get("")
async def list_leads(
    status: Optional[str] = Query(None),
    pipeline_stage: Optional[str] = Query(None),
    assigned_to: Optional[str] = Query(None),
    search: Optional[str] = Query(None, description="Cerca nome, cognome, email, azienda"),
    score: Optional[str] = Query(None, description="high | medium | low"),
    limit: int = Query(20, ge=1, le=500),
    last_doc_id: Optional[str] = Query(None),
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    return await service.list_leads(
        status=status,
        pipeline_stage=pipeline_stage,
        assigned_to=assigned_to,
        search=search,
        score=score,
        limit=limit,
        last_doc_id=last_doc_id,
    )


@router.get("/prospects")
async def list_prospects(
    search: Optional[str] = Query(None, description="Cerca nome, azienda, ruolo, città"),
    segment: Optional[str] = Query(None, description="customFields.segmento"),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    user: UserRecord = Depends(require_sales),
):
    """Prospect importati in blocco (importBatch "prospect-*"). Sola lettura."""
    service = LeadService()
    return await service.list_prospects(
        search=search, segment=segment, page=page, per_page=per_page,
    )


@router.post("", status_code=201)
async def create_lead(
    data: LeadCreate,
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    existing = await service.find_by_email(data.email)
    if existing:
        raise HTTPException(409, f"Lead con email {data.email} già presente (id: {existing['id']})")

    lead = await service.create_lead(data, created_by=user.uid)
    # Background jobs must never break the save response
    try:
        await enqueue_task("recalculate-score", {"lead_id": lead["id"]})
        # Enrichment automatico: ritardo 5s per non appesantire la risposta
        await enqueue_task("enrich-lead", {"lead_id": lead["id"]}, delay_seconds=5)
    except Exception:
        logger.warning("enqueue_task failed for lead %s", lead["id"], exc_info=True)
    return lead


@router.get("/{lead_id}")
async def get_lead(
    lead_id: str,
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    lead = await service.get_lead_with_activities(lead_id)
    if not lead:
        raise HTTPException(404, "Lead non trovato")
    return lead


@router.patch("/{lead_id}")
async def update_lead(
    lead_id: str,
    data: LeadUpdate,
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    updated = await service.update_lead(lead_id, data, updated_by=user.uid)
    if not updated:
        raise HTTPException(404, "Lead non trovato")
    try:
        await enqueue_task("recalculate-score", {"lead_id": lead_id})
    except Exception:
        logger.warning("enqueue_task failed for lead %s", lead_id, exc_info=True)
    return updated


@router.patch("/{lead_id}/stage")
async def update_stage(
    lead_id: str,
    data: LeadStageUpdate,
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    updated = await service.update_stage(lead_id, data, updated_by=user.uid)
    if not updated:
        raise HTTPException(404, "Lead non trovato")
    return updated


@router.delete("/{lead_id}", status_code=204)
async def delete_lead(
    lead_id: str,
    user: UserRecord = Depends(require_sales),
):
    service = LeadService()
    await service.delete_lead(lead_id)


@router.post("/{lead_id}/enrich")
async def enrich_lead(
    lead_id: str,
    user: UserRecord = Depends(require_sales),
):
    """
    Forza re-enrichment manuale di un lead.
    I dati arrivano in background entro pochi secondi via Cloud Task.
    """
    from app.services.lead_service import LeadService as _LS
    svc = _LS()
    lead = await svc.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "Lead non trovato")
    ok = await enqueue_task("enrich-lead", {"lead_id": lead_id})
    if not ok:
        raise HTTPException(503, "Impossibile avviare l'enrichment in background. Riprova.")
    return {"message": "Enrichment avviato — i dati saranno disponibili tra pochi secondi"}


@router.post("/import", status_code=201)
async def import_leads(
    file: UploadFile = File(...),
    user: UserRecord = Depends(require_sales),
):
    filename = file.filename.lower()
    service = LeadService()

    if filename.endswith('.csv'):
        content = await file.read()
        results = await service.import_csv(content.decode('utf-8'), user.uid)
    elif filename.endswith(('.xlsx', '.xls')):
        content = await file.read()
        results = await service.import_excel(content, user.uid)
    else:
        raise HTTPException(400, "Formato non supportato. Usa CSV o XLSX.")

    return results
