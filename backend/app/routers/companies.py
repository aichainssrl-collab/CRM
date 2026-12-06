"""
Aziende trovate tramite ricerca (F7) — /api/v1/companies/

Solo dati d'impresa, separati dai lead. Nessun endpoint qui crea lead o
avvia invii: vedi ADR-006.
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.deps import require_admin, require_sales, UserRecord
from app.services import openapi_company_service as svc

router = APIRouter()


class DiscoveryFilters(BaseModel):
    atecoCode: Optional[str] = Field(None, max_length=10)
    province: Optional[str] = Field(None, min_length=2, max_length=2)
    townCode: Optional[str] = Field(None, max_length=4)
    companyName: Optional[str] = Field(None, max_length=120)
    minTurnover: Optional[int] = Field(None, ge=0)
    maxTurnover: Optional[int] = Field(None, ge=0)
    minEmployees: Optional[int] = Field(None, ge=0)
    maxEmployees: Optional[int] = Field(None, ge=0)
    legalFormCode: Optional[str] = Field(None, max_length=4)
    activityStatus: Optional[str] = "ATTIVA"
    lat: Optional[float] = Field(None, ge=-90, le=90)
    long: Optional[float] = Field(None, ge=-180, le=180)
    radius: Optional[int] = Field(None, ge=1, le=200_000)


class DiscoveryBody(BaseModel):
    filters: DiscoveryFilters
    limit: int = Field(50, ge=1)
    enrichment: Literal["start", "advanced"] = "start"


def _raise(exc: svc.OpenapiError):
    raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/discovery/status")
async def discovery_status(user: UserRecord = Depends(require_sales)):
    return svc.status()


@router.post("/discovery/count")
async def discovery_count(body: DiscoveryFilters, user: UserRecord = Depends(require_sales)):
    """Conteggio senza scaricare i record (dryRun)."""
    try:
        return await svc.count(body.model_dump(exclude_none=True))
    except svc.OpenapiError as exc:
        _raise(exc)


@router.post("/discovery/openapi")
async def discovery_openapi(body: DiscoveryBody, user: UserRecord = Depends(require_admin)):
    """Ricerca a pagamento: solo admin, con tetto di record per esecuzione."""
    try:
        return await svc.discover(
            body.filters.model_dump(exclude_none=True),
            limit=body.limit,
            enrichment=body.enrichment,
            user_id=user.uid,
        )
    except svc.OpenapiError as exc:
        _raise(exc)


@router.get("/discovery/runs")
async def discovery_runs(
    limit: int = Query(20, ge=1, le=100),
    user: UserRecord = Depends(require_sales),
):
    return await svc.list_runs(limit)


@router.get("")
async def list_companies(
    province: Optional[str] = Query(None, min_length=2, max_length=2),
    ateco: Optional[str] = Query(None, max_length=10),
    q: Optional[str] = Query(None, max_length=120),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    user: UserRecord = Depends(require_sales),
):
    return await svc.list_companies(province=province, ateco_prefix=ateco, q=q, skip=skip, limit=limit)


@router.get("/{company_id}")
async def get_company(company_id: str, user: UserRecord = Depends(require_sales)):
    company = await svc.get_company(company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Azienda non trovata")
    return company
