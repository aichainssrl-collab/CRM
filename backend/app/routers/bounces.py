"""
Webhook Resend (F2) e stato dei rimbalzi — /api/v1/webhooks/, /api/v1/bounces/.
"""
import json

from fastapi import APIRouter, Depends, HTTPException, Request

from app.deps import require_admin, require_sales, UserRecord
from app.services import bounce_service as bs

router = APIRouter()
public_router = APIRouter()


@public_router.post("/resend")
async def resend_webhook(request: Request):
    """Eventi Resend (bounced, complained, delivered...). Firma Svix obbligatoria."""
    raw = await request.body()
    headers = {
        "svix-id": request.headers.get("svix-id", ""),
        "svix-timestamp": request.headers.get("svix-timestamp", ""),
        "svix-signature": request.headers.get("svix-signature", ""),
    }
    if not bs.verify_resend_signature(raw, headers, bs.settings.RESEND_WEBHOOK_SECRET):
        raise HTTPException(status_code=403, detail="Firma webhook non valida")

    try:
        payload = json.loads(raw)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    return await bs.handle_resend_event(payload)


@router.get("/status")
async def bounce_status(user: UserRecord = Depends(require_sales)):
    """Bounce rate e stato della sospensione invii marketing."""
    return {
        "suspended": await bs.is_marketing_suspended(),
        **await bs.check_bounce_rate(),
    }


@router.post("/resume")
async def resume_marketing(user: UserRecord = Depends(require_admin)):
    """Riattiva gli invii marketing dopo una sospensione. Solo admin."""
    await bs.resume_marketing(user.uid)
    return {"success": True, "suspended": False}
