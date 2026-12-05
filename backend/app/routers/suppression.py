"""
Gestione della lista "non contattare" (F1) per gli utenti CRM.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from app.deps import require_admin, require_sales, UserRecord
from app.services.suppression_service import (
    add_suppression,
    is_suppressed,
    list_suppressions,
    REASON_COMPLAINT,
    REASON_MANUAL,
    REASON_UNSUBSCRIBED,
)

router = APIRouter()

_VALID_REASONS = {REASON_MANUAL, REASON_UNSUBSCRIBED, REASON_COMPLAINT}


class SuppressionCreate(BaseModel):
    email: EmailStr
    reason: str = Field(default=REASON_MANUAL)
    note: str = ""


@router.get("")
async def list_suppression_entries(
    limit: int = 100,
    offset: int = 0,
    user: UserRecord = Depends(require_sales),
):
    return {"items": await list_suppressions(limit=limit, offset=offset)}


@router.get("/check")
async def check_suppression(
    email: str,
    user: UserRecord = Depends(require_sales),
):
    return {"email": email, "suppressed": await is_suppressed(email)}


@router.post("", status_code=201)
async def create_suppression_entry(
    data: SuppressionCreate,
    user: UserRecord = Depends(require_admin),
):
    if data.reason not in _VALID_REASONS:
        raise HTTPException(422, f"reason deve essere uno di: {sorted(_VALID_REASONS)}")
    doc = await add_suppression(
        data.email,
        reason=data.reason,
        source=f"crm:{user.uid}",
        lead_id="",
    )
    return doc


@router.delete("/{entry_id}")
async def delete_suppression_entry(
    entry_id: str,
    user: UserRecord = Depends(require_admin),
):
    from app.services.db_service import db
    result = await db["suppression_list"].delete_one({"_id": entry_id})
    if result.deleted_count == 0:
        raise HTTPException(404, "Voce non trovata")
    return {"success": True}
