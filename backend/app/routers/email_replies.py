"""
Email replies API (F15) — /api/v1/email-replies

Le risposte ricevute, già classificate dal servizio. Serve solo a leggerle:
il flusso automatico (stop sequenze, opt-out, passaggio a umano) avviene
all'arrivo, via webhook Resend.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.deps import require_sales, UserRecord
from app.services import reply_service

router = APIRouter()


@router.get("")
async def list_replies(
    classification: Optional[str] = None,
    leadId: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    user: UserRecord = Depends(require_sales),
):
    items = await reply_service.list_replies(
        classification=classification or None,
        lead_id=leadId or None,
        limit=limit,
        offset=offset,
    )
    return {"items": items, "count": len(items)}


@router.get("/{reply_id}")
async def get_reply(
    reply_id: str,
    user: UserRecord = Depends(require_sales),
):
    doc = await reply_service.get_reply(reply_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Risposta non trovata")
    return doc
