"""
F14 — Outbox con approvazione.

Le email delle sequenze con `requiresApproval` attendono una decisione umana
prima dell'invio: una alla volta, con il contesto del lead per la revisione.
La semantica riusa quella HITL di `agent_governance` (decisione lato server,
verificata — P8). Nessuna approvazione di massa: ogni email va decisa
singolarmente. L'invio automatico (`requiresApproval=False`) è una scelta
esplicita dell'admin per singola sequenza.
"""
import logging
from typing import Optional

from app.services.db_service import db, new_id, utcnow, _to_dict
from app.services.email_service import send_email_ex, CATEGORY_MARKETING
from app.services.suppression_service import marketing_footer

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_SENT = "sent"
STATUS_REJECTED = "rejected"


def _render_body(lead: dict, body_html: str) -> str:
    first_name = lead.get("firstName") or ""
    body = body_html.replace("{firstName}", first_name)
    body = body.replace("{company}", lead.get("companyName") or "")
    return body + marketing_footer(lead.get("email") or "", source="sequence")


def _context(lead: dict) -> dict:
    """Contesto per la revisione: azienda, provenienza, verifica, segnali."""
    return {
        "companyName": lead.get("companyName"),
        "source": lead.get("source"),
        "enrichmentSource": lead.get("enrichmentSource"),
        "emailStatus": lead.get("emailStatus") or "non verificato",
        "score": lead.get("score"),
        "painPoints": lead.get("painPoints"),
        "timeline": lead.get("timeline"),
    }


async def queue_step(seq: dict, enrollment: dict, lead: dict, step_index: int) -> dict:
    """
    Mette in coda lo step per l'approvazione (idempotente per iscrizione+step).
    """
    existing = await db["email_outbox"].find_one({
        "enrollmentId": enrollment["id"],
        "stepIndex": step_index,
        "status": STATUS_PENDING,
        "deletedAt": None,
    })
    if existing:
        return _to_dict(existing)

    steps = seq.get("steps") or []
    if step_index >= len(steps):
        return {}
    step = steps[step_index]
    subject = (step.get("subject") or "").replace("{firstName}", lead.get("firstName") or "")

    now = utcnow()
    doc = {
        "_id": new_id(),
        "sequenceId": seq.get("id") or seq.get("_id"),
        "enrollmentId": enrollment["id"],
        "stepIndex": step_index,
        "leadId": lead.get("_id"),
        "to": lead.get("email"),
        "subject": subject,
        "bodyHtml": _render_body(lead, step.get("bodyHtml") or ""),
        "status": STATUS_PENDING,
        "context": _context(lead),
        "createdAt": now,
        "updatedAt": now,
        "decidedAt": None,
        "decidedBy": None,
        "sentAt": None,
        "emailId": None,
        "deletedAt": None,
    }
    await db["email_outbox"].insert_one(doc)
    logger.info("[OUTBOX] Step %s in coda per approvazione (enrollment=%s)", step_index, enrollment["id"])
    return _to_dict(doc)


async def list_items(status: Optional[str] = None, limit: int = 50, offset: int = 0) -> list[dict]:
    query = {"deletedAt": None}
    if status:
        query["status"] = status
    cursor = db["email_outbox"].find(query).sort("createdAt", -1).skip(offset).limit(min(limit, 200))
    return [_to_dict(d) async for d in cursor]


async def edit_item(
    item_id: str,
    subject: str,
    body_html: str,
    user_id: str,
) -> Optional[dict]:
    """Modifica l'email in attesa di approvazione (tasto E)."""
    now = utcnow()
    doc = await db["email_outbox"].find_one_and_update(
        {"_id": item_id, "status": STATUS_PENDING, "deletedAt": None},
        {"$set": {
            "subject": subject,
            "bodyHtml": body_html,
            "updatedAt": now,
        }},
        return_document=True,
    )
    return _to_dict(doc) if doc else None


async def approve(item_id: str, user_id: str) -> Optional[dict]:
    """Approva e invia (tasto A). L'invio passa dal choke point marketing (F1/F2/F4)."""
    now = utcnow()
    item = await db["email_outbox"].find_one_and_update(
        {"_id": item_id, "status": STATUS_PENDING, "deletedAt": None},
        {"$set": {"status": "approved", "decidedBy": user_id, "decidedAt": now, "updatedAt": now}},
        return_document=True,
    )
    if not item:
        return None

    result = await send_email_ex(
        to=item["to"],
        subject=item["subject"],
        html=item["bodyHtml"],
        idempotency_key=f"outbox/{item_id}",
        category=CATEGORY_MARKETING,
    )
    if not result.get("ok"):
        # Invio fallito (es. violazione F4 dopo una modifica): torna revisionabile
        await db["email_outbox"].update_one(
            {"_id": item_id},
            {"$set": {"status": STATUS_PENDING, "decidedBy": None, "decidedAt": None, "updatedAt": utcnow()}},
        )
        logger.warning("[OUTBOX] Invio fallito per %s: %s", item_id, result.get("error"))
        return {"ok": False, "error": result.get("error"), "status": STATUS_PENDING}

    await db["email_outbox"].update_one(
        {"_id": item_id},
        {"$set": {"status": STATUS_SENT, "sentAt": utcnow(), "emailId": result.get("id")}},
    )
    await db["email_sends"].insert_one({
        "_id": new_id(),
        "sequenceId": item["sequenceId"],
        "enrollmentId": item["enrollmentId"],
        "leadId": item.get("leadId"),
        "stepIndex": item["stepIndex"],
        "emailId": result.get("id"),
        "subject": item["subject"],
        "sentAt": utcnow(),
    })
    from app.services.email_sequence_service import advance_enrollment
    await advance_enrollment(item["sequenceId"], item["enrollmentId"], from_step=item["stepIndex"])
    await _audit(user_id, "approve", item)
    logger.info("[OUTBOX] Approvata e inviata %s a %s", item_id, item.get("to"))
    return {"ok": True, "status": STATUS_SENT, "emailId": result.get("id")}


async def reject(item_id: str, user_id: str) -> Optional[dict]:
    """Rifiuta l'email (tasto R): lo step viene saltato, la sequenza continua."""
    now = utcnow()
    item = await db["email_outbox"].find_one_and_update(
        {"_id": item_id, "status": STATUS_PENDING, "deletedAt": None},
        {"$set": {"status": STATUS_REJECTED, "decidedBy": user_id, "decidedAt": now, "updatedAt": now}},
        return_document=True,
    )
    if not item:
        return None

    from app.services.email_sequence_service import advance_enrollment
    await advance_enrollment(item["sequenceId"], item["enrollmentId"], from_step=item["stepIndex"])
    await _audit(user_id, "reject", item)
    logger.info("[OUTBOX] Rifiutata %s (step %s saltato)", item_id, item["stepIndex"])
    return {"ok": True, "status": STATUS_REJECTED}


async def _audit(user_id: str, action: str, item: dict) -> None:
    """Ogni decisione finisce nel log di audit (roadmap, contratti API)."""
    try:
        from app.services.audit_service import log_action
        await log_action(
            user_id=user_id,
            action="update",
            entity_type="sequence",
            entity_id=item.get("sequenceId") or "",
            description=f"outbox {action} (step {item.get('stepIndex')} a {item.get('to')})",
            changes={"outboxId": item.get("_id") or item.get("id"), "decision": action},
        )
    except Exception:
        logger.exception("audit outbox fallito")
