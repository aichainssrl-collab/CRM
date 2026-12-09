"""
Email Outbox API (F14) — /api/v1/outbox/

Revisione una email alla volta: contesto del lead accanto, decisioni
singole (approva / modifica / rifiuta). Nessuna approvazione di massa.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.deps import require_sales, UserRecord
from app.services import email_outbox_service as outbox

router = APIRouter()


class OutboxEdit(BaseModel):
    subject: str
    bodyHtml: str


@router.get("")
async def list_outbox(
    status: str = "pending",
    limit: int = 50,
    offset: int = 0,
    user: UserRecord = Depends(require_sales),
):
    items = await outbox.list_items(status=status or None, limit=limit, offset=offset)
    return {"items": items, "count": len(items)}


@router.patch("/{item_id}")
async def edit_outbox_item(
    item_id: str,
    body: OutboxEdit,
    user: UserRecord = Depends(require_sales),
):
    doc = await outbox.edit_item(item_id, body.subject, body.bodyHtml, user.uid)
    if not doc:
        raise HTTPException(404, "Voce non trovata o già decisa")
    return doc


@router.post("/{item_id}/approve")
async def approve_outbox_item(
    item_id: str,
    user: UserRecord = Depends(require_sales),
):
    result = await outbox.approve(item_id, user.uid)
    if result is None:
        raise HTTPException(404, "Voce non trovata o già decisa")
    return result


@router.post("/{item_id}/reject")
async def reject_outbox_item(
    item_id: str,
    user: UserRecord = Depends(require_sales),
):
    result = await outbox.reject(item_id, user.uid)
    if result is None:
        raise HTTPException(404, "Voce non trovata o già decisa")
    return result
