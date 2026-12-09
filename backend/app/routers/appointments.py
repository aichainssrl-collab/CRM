"""
Appointments API (F16) — /api/v1/appointments/

Appuntamenti legati a lead/deal, agenda con intervallo di tempo,
promemoria email al referente.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.deps import require_sales, UserRecord
from app.schemas.appointment import AppointmentCreate, AppointmentUpdate, CompleteRequest
from app.services import appointment_service as svc
from app.services import appointment_reminder_service as rem

router = APIRouter()


# ── Promemoria (prima di /{id} per non catturare "reminders") ──

@router.post("/reminders/send")
async def send_reminders(
    body: Optional[BaseModel] = None,
    user: UserRecord = Depends(require_sales),
):
    return await rem.send_due_appointment_reminders()


@router.get("/reminders")
async def list_reminders(
    limit: int = Query(50, ge=1, le=200),
    user: UserRecord = Depends(require_sales),
):
    return {"reminders": await rem.list_recent_reminders(limit)}


# ── CRUD ──

@router.get("")
async def list_appointments(
    start: datetime = Query(...),
    end: datetime = Query(...),
    assignedTo: Optional[str] = None,
    status: Optional[str] = None,
    leadId: Optional[str] = None,
    user: UserRecord = Depends(require_sales),
):
    items = await svc.list_appointments(
        start, end,
        assigned_to=assignedTo or None,
        status=status or None,
        lead_id=leadId or None,
    )
    return {"items": items, "count": len(items)}


@router.post("", status_code=201)
async def create_appointment(
    body: AppointmentCreate,
    user: UserRecord = Depends(require_sales),
):
    return await svc.create_appointment(body, user.uid)


@router.get("/{appointment_id}")
async def get_appointment(
    appointment_id: str,
    user: UserRecord = Depends(require_sales),
):
    doc = await svc.get_appointment(appointment_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Appuntamento non trovato")
    return doc


@router.patch("/{appointment_id}")
async def update_appointment(
    appointment_id: str,
    body: AppointmentUpdate,
    user: UserRecord = Depends(require_sales),
):
    try:
        doc = await svc.update_appointment(appointment_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if not doc:
        raise HTTPException(status_code=404, detail="Appuntamento non trovato")
    return doc


@router.post("/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: str,
    user: UserRecord = Depends(require_sales),
):
    try:
        doc = await svc.cancel_appointment(appointment_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not doc:
        raise HTTPException(status_code=404, detail="Appuntamento non trovato")
    return doc


@router.post("/{appointment_id}/complete")
async def complete_appointment(
    appointment_id: str,
    body: CompleteRequest | None = None,
    user: UserRecord = Depends(require_sales),
):
    try:
        doc = await svc.complete_appointment(
            appointment_id, no_show=bool(body and body.noShow)
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not doc:
        raise HTTPException(status_code=404, detail="Appuntamento non trovato")
    return doc
