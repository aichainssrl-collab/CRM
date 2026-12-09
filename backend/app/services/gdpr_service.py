"""
GDPR — consensi, esportazione (Art. 20) e cancellazione (Art. 17).

La cancellazione ANONIMIZZA i dati personali in tutte le collezioni che li
contengono. Non elimina i documenti: restano i record di business con i campi
personali rimossi.

Dato minimo conservato dopo la cancellazione: l'hash dell'indirizzo email
nella lista "non contattare" (suppression_list), per non inviare più email
marketing a chi ha chiesto la cancellazione. L'email in chiaro non resta.

Conservati per obbligo di legge (Art. 17(3)(b) GDPR) e NON anonimizzati:
- `gdpr_consents` (traccia immutabile di consensi e cancellazioni)
- `invoices`, `proposals`, `documents` (documenti fiscali/commerciali)
"""
import hashlib
import json
import re
from typing import Any, Iterable, Optional

from app.services.db_service import db, utcnow, new_id
from app.services.activity_service import list_activities
from app.services.task_service import list_tasks
from app.services.suppression_service import (
    add_suppression,
    normalize_email,
    REASON_GDPR_ERASURE,
)

ERASED = "[cancellato GDPR]"


async def log_consent(
    lead_id: str,
    action: str,
    purpose: str,
    consent_text: str,
    ip: str,
    policy_version: str = "2.1",
    granted_by: Optional[str] = None,
) -> str:
    """Registra consenso in gdpr_consents — APPEND-ONLY."""
    now = utcnow()
    payload = {
        "leadId": lead_id,
        "action": action,
        "purpose": purpose,
        "consentText": consent_text,
        "policyVersion": policy_version,
        "ipAddress": ip,
        "createdAt": now,
    }
    if granted_by:
        payload["grantedBy"] = granted_by
    payload["dataHash"] = hashlib.sha256(
        json.dumps(payload, default=str, sort_keys=True).encode()
    ).hexdigest()

    consent_id = new_id()
    await db["gdpr_consents"].insert_one({"_id": consent_id, **payload})
    return consent_id


def _lead_tokens(lead: dict) -> list[str]:
    """Identificatori personali da rimuovere dai testi liberi."""
    tokens = {
        lead.get("email") or "",
        lead.get("firstName") or "",
        lead.get("lastName") or "",
        lead.get("phone") or "",
        (lead.get("firstName") or "") + " " + (lead.get("lastName") or ""),
    }
    tokens = {t.strip() for t in tokens if t and t.strip()}
    return sorted(tokens, key=len, reverse=True)


def _redact_text(value: Any, tokens: list[str]) -> Any:
    """Sostituisce gli identificatori personali nei testi con [cancellato GDPR]."""
    if isinstance(value, str):
        out = value
        for token in tokens:
            out = re.sub(re.escape(token), ERASED, out, flags=re.IGNORECASE)
        return out
    if isinstance(value, dict):
        return {k: _redact_text(v, tokens) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_text(v, tokens) for v in value]
    return value


def _contains_token(value: Any, tokens: list[str]) -> bool:
    if isinstance(value, str):
        low = value.lower()
        return any(t.lower() in low for t in tokens)
    if isinstance(value, dict):
        return any(_contains_token(v, tokens) for v in value.values())
    if isinstance(value, list):
        return any(_contains_token(v, tokens) for v in value)
    return False


async def _update_many(collection: str, query: dict, fields: dict) -> int:
    result = await db[collection].update_many(query, {"$set": fields})
    return result.modified_count


async def _redact_many(
    collection: str,
    text_fields: Iterable[str],
    tokens: list[str],
    query: Optional[dict] = None,
) -> int:
    """
    Redige i campi di testo che contengono identificatori personali.

    Il confronto è lato Python: intercetta anche dict e array annidati
    (es. `args` delle approvazioni, `messages` delle sessioni).
    """
    count = 0
    async for doc in db[collection].find(query or {}):
        updates = {}
        for field in text_fields:
            if field in doc and _contains_token(doc[field], tokens):
                updates[field] = _redact_text(doc[field], tokens)
        if updates:
            await db[collection].update_one({"_id": doc["_id"]}, {"$set": updates})
            count += 1
    return count


async def gdpr_export(lead_id: str) -> dict:
    """Art. 20 GDPR — Portabilità dei dati."""
    doc = await db["leads"].find_one({"_id": lead_id})
    lead = None
    if doc:
        doc = dict(doc)
        doc["id"] = doc.pop("_id")
        lead = doc

    activities = await list_activities(lead_id, limit=1000)

    tasks_cursor = db["tasks"].find({"leadId": lead_id})
    tasks = []
    async for d in tasks_cursor:
        d = dict(d)
        d["id"] = d.pop("_id")
        tasks.append(d)

    consents = []
    async for d in db["gdpr_consents"].find({"leadId": lead_id}):
        d = dict(d)
        d["id"] = d.pop("_id")
        consents.append(d)

    async def _collect(collection: str, query: dict, limit: int = 1000) -> list[dict]:
        out = []
        async for d in db[collection].find(query).limit(limit):
            d = dict(d)
            d["id"] = d.pop("_id")
            out.append(d)
        return out

    email = normalize_email((lead or {}).get("email") or "")
    by_lead_or_email = {"$or": [{"leadId": lead_id}]}
    if email:
        by_lead_or_email = {"$or": [{"leadId": lead_id}, {"email": email}]}

    deals = await _collect("deals", {"leadId": lead_id})
    form_submissions = await _collect("form_submissions", by_lead_or_email)
    bookings = await _collect("bookings", by_lead_or_email)

    enrollments = []
    email_sends = await _collect("email_sends", {"leadId": lead_id})
    async for seq in db["email_sequences"].find({"deletedAt": None}):
        for enr in seq.get("enrollments") or []:
            if enr.get("leadId") == lead_id or (
                email and normalize_email(enr.get("leadEmail") or "") == email
            ):
                enr = dict(enr)
                enr["sequenceId"] = seq["_id"]
                enrollments.append(enr)

    whatsapp_conversations = await _collect("whatsapp_conversations", {"leadId": lead_id})
    whatsapp_messages: list[dict] = []
    for conv in whatsapp_conversations:
        whatsapp_messages.extend(
            await _collect("whatsapp_messages", {"conversationId": conv["id"]})
        )

    reply_query = {"$or": [{"leadId": lead_id}]}
    if email:
        reply_query = {"$or": [{"leadId": lead_id}, {"fromEmail": email}]}
    email_replies = await _collect("email_replies", reply_query)

    return {
        "exported_at": utcnow().isoformat(),
        "lead": lead,
        "activities": activities,
        "tasks": tasks,
        "deals": deals,
        "form_submissions": form_submissions,
        "bookings": bookings,
        "email_enrollments": enrollments,
        "email_sends": email_sends,
        "email_replies": email_replies,
        "whatsapp_conversations": whatsapp_conversations,
        "whatsapp_messages": whatsapp_messages,
        "gdpr_consents": consents,
    }


async def gdpr_erase(lead_id: str, erased_by_uid: str) -> None:
    """
    Art. 17 GDPR — Diritto all'oblio. Anonimizza, non cancella.

    Copre lead, iscrizioni, invii, attività, form, prenotazioni, conversazioni
    WhatsApp, notifiche, memoria e tracce dell'agente. Restano solo i documenti
    fiscali (invoices/proposals/documents) e la traccia dei consensi.
    """
    lead = await db["leads"].find_one({"_id": lead_id})
    if not lead:
        return

    email = normalize_email(lead.get("email") or "")
    tokens = _lead_tokens(lead)
    now = utcnow()

    # 1. Conservazione minima: solo hash dell'email, per rispettare l'opt-out.
    if email:
        await add_suppression(
            email,
            reason=REASON_GDPR_ERASURE,
            source="gdpr",
            lead_id=lead_id,
            keep_email=False,
        )

    # 2. Documento del lead.
    await db["leads"].update_one(
        {"_id": lead_id},
        {"$set": {
            "firstName": "CANCELLATO",
            "lastName": "GDPR",
            "email": f"gdpr-erased-{lead_id}@deleted.invalid",
            "phone": None,
            "linkedinUrl": None,
            "companyName": None,
            "roleTitle": None,
            "notes": None,
            "customFields": {},
            "utm": None,
            "landingPage": None,
            "referrerUrl": None,
            "painPoints": None,
            "deletedAt": now,
            "updatedAt": now,
        }},
    )

    # 3. Record legati per leadId o email.
    await _update_many("activities", {"leadId": lead_id}, {
        "title": ERASED, "body": ERASED, "description": ERASED, "metadata": {},
    })
    await _update_many("tasks", {"leadId": lead_id}, {
        "title": ERASED, "description": ERASED,
    })
    await _update_many("deals", {"leadId": lead_id}, {"notes": None})
    await _update_many("email_sends", {"leadId": lead_id}, {"subject": ERASED})

    reply_query = {"$or": [{"leadId": lead_id}, {"fromEmail": email}]} if email else {"leadId": lead_id}
    await _update_many("email_replies", reply_query, {
        "subject": ERASED, "textSnippet": ERASED, "fromEmail": None, "to": [],
    })

    form_query = {"$or": [{"leadId": lead_id}, {"email": email}]} if email else {"leadId": lead_id}
    await _update_many("form_submissions", form_query, {
        "email": None, "ip": None, "userAgent": None,
        "data": {"firstName": ERASED, "lastName": ERASED, "email": None,
                 "phone": None, "message": ERASED},
    })

    booking_query = {"$or": [{"leadId": lead_id}, {"email": email}]} if email else {"leadId": lead_id}
    await _update_many("bookings", booking_query, {
        "firstName": ERASED, "lastName": ERASED, "email": None,
        "phone": None, "message": ERASED,
    })
    if email:
        await _update_many("booking_slots", {"bookedBy": email}, {"bookedBy": ERASED})

    # 4. Iscrizioni alle sequenze: stato finale e rimozione dell'email in chiaro.
    #    L'opt-out è garantito dalla suppression_list (hash), non più da leadEmail.
    async for seq in db["email_sequences"].find({}):
        enrollments = seq.get("enrollments") or []
        changed = False
        for enr in enrollments:
            if enr.get("leadId") == lead_id or (
                email and normalize_email(enr.get("leadEmail") or "") == email
            ):
                enr["leadEmail"] = None
                enr["leadName"] = ERASED
                if enr.get("status") not in ("completed", "unsubscribed"):
                    enr["status"] = "unsubscribed"
                    enr["completedAt"] = now
                    enr["nextSendAt"] = None
                changed = True
        if changed:
            await db["email_sequences"].update_one(
                {"_id": seq["_id"]}, {"$set": {"enrollments": enrollments}}
            )

    # 5. Conversazioni WhatsApp.
    conv_ids = []
    async for conv in db["whatsapp_conversations"].find(
        {"$or": [{"leadId": lead_id}, {"leadName": {"$in": tokens}}]}
    ):
        conv_ids.append(conv["_id"])
        await db["whatsapp_conversations"].update_one(
            {"_id": conv["_id"]},
            {"$set": {"phone": None, "leadName": ERASED, "leadId": None}},
        )
    if conv_ids:
        await _update_many("whatsapp_messages", {"conversationId": {"$in": conv_ids}}, {
            "body": ERASED,
        })

    # 6. Notifiche, feed e log con testo libero: redazione mirata.
    await _redact_many("notifications", ("title", "body"), tokens)
    await _redact_many("activity_feed", ("description", "metadata"), tokens)
    await _redact_many("audit_log", ("description", "changes"), tokens)

    # 7. Tracce dell'agente (sessioni, run, memoria, approvazioni, export).
    await _redact_many("agent_sessions", ("messages", "lastEntity"), tokens)
    await _redact_many("agent_runs", ("message", "replyPreview"), tokens)
    await _redact_many("marketing_conversations", ("title", "messages"), tokens)
    await _redact_many("agent_memory", ("text",), tokens)
    await _redact_many("agent_approvals", ("args",), tokens)
    await _redact_many("agent_actions", ("meta",), tokens)
    await _redact_many("agent_exports", ("csv",), tokens)

    # 8. Traccia della cancellazione (append-only).
    await log_consent(
        lead_id=lead_id,
        action="deletion_completed",
        purpose="all",
        consent_text="GDPR Art.17 — Diritto all'oblio",
        ip="system",
        policy_version="GDPR Art.17",
        granted_by=erased_by_uid,
    )
