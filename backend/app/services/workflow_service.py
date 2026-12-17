"""
Workflow automation — rules that fire actions when a trigger matches a condition.
"""
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from app.services.db_service import db, new_id, utcnow, _to_dict
import logging

logger = logging.getLogger(__name__)


def _parse_date(value: Any) -> Optional[datetime]:
    """Converte stringhe/data in datetime UTC BSON-safe; None se non parsabile.

    Supporta date relative: +3d (3 giorni), +7d, +1w (1 settimana), +2h (2 ore),
    +30m (30 minuti). Il "+" è obbligatorio per il formato relativo.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        value = value.strip()
        # CRM-16: date relative (+3d, +1w, +2h, +30m)
        m = re.match(r"^\+(\d+)([mhdw])$", value, re.IGNORECASE)
        if m:
            n = int(m.group(1))
            unit = m.group(2).lower()
            now = datetime.now(timezone.utc)
            if unit == "m":
                return now + timedelta(minutes=n)
            if unit == "h":
                return now + timedelta(hours=n)
            if unit == "d":
                return now + timedelta(days=n)
            if unit == "w":
                return now + timedelta(weeks=n)
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            return None
    return None

TRIGGERS = ("lead_created", "deal_stage_changed", "proposal_accepted", "task_completed", "manual", "date_reached")

ACTION_TYPES = ("create_task", "add_tag", "update_lead_status", "send_notification", "send_email")

OPS = ("eq", "ne", "contains", "gte", "lte", "in", "email_responded", "email_not_responded")


def evaluate_condition(entity: dict, cond: dict) -> bool:
    field = cond.get("field", "")
    op = cond.get("op", "eq")
    expected = cond.get("value")
    actual = entity.get(field) if entity else None

    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "contains":
        if isinstance(actual, list):
            return expected in actual
        return expected is not None and str(expected).lower() in str(actual or "").lower()
    if op == "gte":
        try:
            return float(actual) >= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "lte":
        try:
            return float(actual) <= float(expected)
        except (TypeError, ValueError):
            return False
    if op == "in":
        if not isinstance(expected, (list, tuple)):
            return False
        return actual in expected
    # CRM-17: condizioni basate sulla risposta email
    if op == "email_responded":
        return bool(entity.get("emailResponded"))
    if op == "email_not_responded":
        return not entity.get("emailResponded")
    return False


def matches_conditions(entity: dict, conditions: list[dict]) -> bool:
    if not conditions:
        return True
    return all(evaluate_condition(entity, c) for c in conditions)


def _extract_entity_fields(trigger: str, entity: dict) -> dict:
    """Normalize incoming entity into a flat dict for condition evaluation."""
    if not entity:
        return {}
    return {
        "id": entity.get("id") or entity.get("_id"),
        "status": entity.get("status"),
        "stage": entity.get("stage"),
        "source": entity.get("source"),
        "industry": entity.get("industry"),
        "score": entity.get("score"),
        "tags": entity.get("tags") or [],
        "email": entity.get("email") or entity.get("clientEmail"),
        "company": entity.get("company") or entity.get("clientName"),
        "assignedTo": entity.get("assignedTo"),
        "title": entity.get("title") or entity.get("name"),
        "trigger": trigger,
    }


async def execute_action(action: dict, entity: dict, run_by: str, trigger: str = "") -> dict:
    """Execute a single workflow action. Returns result summary."""
    action_type = action.get("type")
    target_id = entity.get("id") or entity.get("_id")
    now = utcnow()

    if action_type == "create_task":
        # CRM-21: per trigger su deal, usa il lead collegato non l'id del deal
        task_lead_id = target_id
        if trigger == "deal_stage_changed" and entity.get("leadId"):
            task_lead_id = entity["leadId"]
        doc = {
            "_id": new_id(),
            "leadId": task_lead_id,
            "title": action.get("title") or f"Workflow task: {entity.get('title') or entity.get('name') or target_id}",
            "description": action.get("description", ""),
            "dueDate": _parse_date(action.get("dueDate")),
            "priority": action.get("priority", "medium"),
            "status": "open",
            "assignedTo": action.get("assignedTo") or entity.get("assignedTo") or run_by,
            "createdBy": run_by,
            "createdAt": now,
            "updatedAt": now,
            "completedAt": None,
            "deletedAt": None,
        }
        await db["tasks"].insert_one(doc)
        return {"type": action_type, "ok": True, "taskId": doc["_id"]}

    if action_type == "add_tag":
        tag = action.get("tag", "")
        if not tag or not target_id:
            return {"type": action_type, "ok": False, "error": "missing tag/target"}
        # leads and deals both support tags
        coll = "leads" if entity.get("trigger") == "lead_created" or "status" in entity else "deals"
        if entity.get("stage") is not None:
            coll = "deals"
        await db[coll].update_one(
            {"_id": target_id},
            {"$addToSet": {"tags": tag}, "$set": {"updatedAt": now}},
        )
        return {"type": action_type, "ok": True, "tag": tag, "collection": coll}

    if action_type == "update_lead_status":
        new_status = action.get("status", "")
        if not new_status or not target_id:
            return {"type": action_type, "ok": False, "error": "missing status/target"}
        await db["leads"].update_one(
            {"_id": target_id},
            {"$set": {"status": new_status, "updatedAt": now}},
        )
        return {"type": action_type, "ok": True, "status": new_status}

    if action_type == "send_notification":
        doc = {
            "_id": new_id(),
            "userId": action.get("userId") or entity.get("assignedTo") or run_by,
            "title": action.get("title") or "Workflow",
            "body": action.get("body") or f"Triggered by {entity.get('title') or target_id}",
            "type": "workflow",
            "read": False,
            "createdAt": now,
        }
        await db["notifications"].insert_one(doc)
        return {"type": action_type, "ok": True, "notificationId": doc["_id"]}

    if action_type == "send_email":
        # CRM-22: invio reale via Resend (prima era mock)
        to = action.get("to") or entity.get("email")
        subject = action.get("subject") or "Notifica CRM"
        body = action.get("body") or action.get("html") or ""
        if not to:
            return {"type": action_type, "ok": False, "error": "email destinatario mancante"}
        try:
            from app.services.email_service import send_email_ex, CATEGORY_TRANSACTIONAL
            email_id = await send_email_ex(
                to=to,
                subject=subject,
                html=body,
                category=CATEGORY_TRANSACTIONAL,
                source="workflow",
            )
            return {"type": action_type, "ok": True, "emailId": email_id, "to": to}
        except Exception as exc:
            logger.error(f"Workflow send_email failed: {exc}")
            return {"type": action_type, "ok": False, "error": str(exc)}

    return {"type": action_type, "ok": False, "error": "unknown action"}


async def create_workflow(data: dict, created_by: str) -> dict:
    now = utcnow()
    doc = {
        "_id": new_id(),
        "name": data["name"],
        "description": data.get("description", ""),
        "trigger": data.get("trigger", "manual"),
        "conditions": data.get("conditions") or [],
        "actions": data.get("actions") or [],
        "isActive": data.get("isActive", False),
        # CRM-18: data/ora programmata per trigger date_reached
        "scheduledFor": _parse_date(data.get("scheduledFor")),
        "runCount": 0,
        "lastRunAt": None,
        "createdBy": created_by,
        "createdAt": now,
        "updatedAt": now,
        "deletedAt": None,
    }
    await db["workflows"].insert_one(doc)
    return _to_dict(doc)


async def list_workflows(only_active: bool = False) -> list[dict]:
    query: dict = {"deletedAt": None}
    if only_active:
        query["isActive"] = True
    cursor = db["workflows"].find(query).sort("createdAt", -1)
    docs = await cursor.to_list(length=100)
    return [_to_dict(d) for d in docs]


async def get_workflow(workflow_id: str) -> Optional[dict]:
    doc = await db["workflows"].find_one({"_id": workflow_id, "deletedAt": None})
    return _to_dict(doc) if doc else None


async def update_workflow(workflow_id: str, data: dict) -> Optional[dict]:
    data["updatedAt"] = utcnow()
    doc = await db["workflows"].find_one_and_update(
        {"_id": workflow_id, "deletedAt": None},
        {"$set": data},
        return_document=True,
    )
    return _to_dict(doc) if doc else None


async def delete_workflow(workflow_id: str) -> bool:
    now = utcnow()
    result = await db["workflows"].update_one(
        {"_id": workflow_id, "deletedAt": None},
        {"$set": {"deletedAt": now, "updatedAt": now}},
    )
    return result.modified_count > 0


async def toggle_workflow(workflow_id: str) -> Optional[dict]:
    wf = await get_workflow(workflow_id)
    if not wf:
        return None
    return await update_workflow(workflow_id, {"isActive": not wf.get("isActive", False)})


async def run_workflows(trigger: str, entity: dict, run_by: str = "system") -> list[dict]:
    """Run all active workflows matching this trigger. Returns run results."""
    if trigger not in TRIGGERS:
        return []
    fields = _extract_entity_fields(trigger, entity)
    # CRM-17: verifica se il lead ha risposto alle email
    email = fields.get("email")
    if email:
        try:
            reply = await db["email_replies"].find_one({"fromEmail": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
            fields["emailResponded"] = reply is not None
        except Exception:
            fields["emailResponded"] = False
    else:
        fields["emailResponded"] = False
    cursor = db["workflows"].find({"deletedAt": None, "isActive": True, "trigger": trigger})
    workflows = await cursor.to_list(length=100)

    results = []
    for wf in workflows:
        if not matches_conditions(fields, wf.get("conditions") or []):
            continue
        action_results = []
        for action in wf.get("actions") or []:
            try:
                action_results.append(await execute_action(action, fields, run_by, trigger))
            except Exception as exc:
                logger.error(f"Workflow {wf['_id']} action failed: {exc}")
                action_results.append({"type": action.get("type"), "ok": False, "error": str(exc)})

        await db["workflows"].update_one(
            {"_id": wf["_id"]},
            {
                "$inc": {"runCount": 1},
                "$set": {"lastRunAt": utcnow(), "updatedAt": utcnow()},
            },
        )
        results.append(
            {
                "workflowId": wf["_id"],
                "name": wf.get("name"),
                "actions": action_results,
            }
        )
    return results


async def workflow_stats() -> dict:
    total = await db["workflows"].count_documents({"deletedAt": None})
    active = await db["workflows"].count_documents({"deletedAt": None, "isActive": True})
    cursor = db["workflows"].find({"deletedAt": None}).sort("runCount", -1)
    top = await cursor.to_list(length=5)
    return {
        "total": total,
        "active": active,
        "topRuns": [
            {"id": _to_dict(w).get("id"), "name": w.get("name"), "runCount": w.get("runCount", 0)}
            for w in top
        ],
    }


# CRM-18: trigger a data — esegue workflow programmati la cui ora è scaduta
async def run_scheduled_workflows() -> list[dict]:
    """Esegue workflow con trigger date_reached la cui scheduledFor è scaduta.

    Chiamato dallo scheduler periodico. Ogni workflow scaduto viene eseguito
    una sola volta (disattivato dopo l'esecuzione).
    """
    now = utcnow()
    cursor = db["workflows"].find({
        "deletedAt": None,
        "isActive": True,
        "trigger": "date_reached",
        "scheduledFor": {"$lte": now},
    })
    workflows = await cursor.to_list(length=50)
    results = []
    for wf in workflows:
        entity = {"id": wf["_id"], "name": wf.get("name"), "workflowId": wf["_id"]}
        action_results = []
        for action in wf.get("actions") or []:
            try:
                action_results.append(await execute_action(action, entity, "scheduler", "date_reached"))
            except Exception as exc:
                logger.error(f"Scheduled workflow {wf['_id']} action failed: {exc}")
                action_results.append({"type": action.get("type"), "ok": False, "error": str(exc)})
        # Disattiva dopo l'esecuzione (one-shot)
        await db["workflows"].update_one(
            {"_id": wf["_id"]},
            {
                "$inc": {"runCount": 1},
                "$set": {"lastRunAt": now, "isActive": False, "updatedAt": now},
            },
        )
        results.append({"workflowId": wf["_id"], "name": wf.get("name"), "actions": action_results})
    return results
