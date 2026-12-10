"""
Job in background condivisi tra gli handler HTTP di Cloud Tasks/Scheduler
(`/tasks/handlers/...`) e l'esecuzione locale di `enqueue_task` senza client
Cloud Tasks. Una sola implementazione per percorso.
"""
import logging

from app.services.db_service import db, utcnow

logger = logging.getLogger(__name__)


async def recalculate_score(payload: dict) -> dict:
    from app.services.scoring_service import calculate_lead_score
    new_score = await calculate_lead_score(payload["lead_id"])
    return {"success": True, "score": new_score}


async def send_welcome_email_job(payload: dict) -> dict:
    from app.services.email_service import send_welcome_email

    lead_id = payload["lead_id"]
    lead = await db["leads"].find_one({"_id": lead_id})
    if not lead:
        return {"success": False, "reason": "lead_not_found"}
    lead = dict(lead)
    lead["id"] = lead.pop("_id")
    await send_welcome_email(lead)
    return {"success": True}


async def process_form_submission(payload: dict) -> dict:
    from app.services.lead_service import LeadService

    submission_id = payload.get("submission_id")
    if not submission_id:
        raise ValueError("submission_id richiesto")

    sub_doc = await db["form_submissions"].find_one({"_id": submission_id})
    if not sub_doc:
        return {"success": False, "reason": "submission_not_found"}

    service = LeadService()
    lead = await service.create_or_update_from_form(
        email=sub_doc["email"],
        form_data=sub_doc.get("data", {}),
        form_type=sub_doc.get("formType", "unknown"),
        source=sub_doc.get("source", "form"),
        ip=sub_doc.get("ip", ""),
        user_agent=sub_doc.get("userAgent", ""),
    )

    await db["form_submissions"].update_one(
        {"_id": submission_id},
        {"$set": {"processedAt": utcnow(), "leadId": lead["id"]}},
    )
    return {"success": True, "lead_id": lead["id"]}


async def email_sequence_job(payload: dict) -> dict:
    from app.services.email_service import send_sequence_email

    delivered = await send_sequence_email(
        lead_id=payload["lead_id"],
        sequence=payload["sequence"],
        step=payload.get("step", 0),
    )
    return {"success": True, "delivered": delivered}


async def enrich_lead(payload: dict) -> dict:
    lead_id = payload.get("lead_id")
    if not lead_id:
        return {"success": False, "reason": "missing lead_id"}

    from app.services.enrichment_service import EnrichmentService
    service = EnrichmentService()
    updates = await service.enrich(lead_id)
    return {
        "success": True,
        "lead_id": lead_id,
        "fields_updated": [k for k in updates if k not in ("enrichedAt", "enrichmentSource", "updatedAt")],
    }


async def notify_sales(payload: dict) -> dict:
    lead_id = payload.get("lead_id")
    lead = await db["leads"].find_one({"_id": lead_id})
    if lead:
        from app.services.email_service import send_sales_notification
        lead = dict(lead)
        lead["id"] = lead.pop("_id")
        await send_sales_notification(lead)
    return {"success": True}


async def process_due_enrollments(payload: dict) -> dict:
    from app.services.email_sequence_service import process_due_enrollments as run
    processed = await run()
    return {"success": True, "processed": processed}


async def monitor_competitors(payload: dict) -> dict:
    from app.services.competitor_service import scan_all
    results = await scan_all()
    change_total = sum(int(r.get("changes") or 0) for r in results if r.get("ok"))
    return {
        "success": True,
        "scanned": len(results),
        "changes": change_total,
        "results": results,
    }


# Nome task (come negli URL /tasks/handlers/{name}) → funzione
JOBS = {
    "recalculate-score": recalculate_score,
    "send-welcome-email": send_welcome_email_job,
    "process-form-submission": process_form_submission,
    "email-sequence": email_sequence_job,
    "enrich-lead": enrich_lead,
    "notify-sales": notify_sales,
    "process-due-enrollments": process_due_enrollments,
    "monitor-competitors": monitor_competitors,
}
