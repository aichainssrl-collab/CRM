"""
Ricerca aziende italiane tramite Openapi Company API (F7) — vedi ADR-006.

Solo dati d'impresa dal Registro Imprese: niente contatti, PEC, soci o
amministratori. Le aziende trovate finiscono nella collezione `companies`,
separata dai lead, e non sono collegate a nessun invio.

Modalità mock quando `OPENAPI_COMPANY_TOKEN` è vuoto: dati di esempio fissi,
nessuna chiamata di rete. Di default l'URL è la sandbox di Openapi.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Optional

import httpx

from app.config import settings
from app.services.db_service import db, new_id, utcnow, _to_dict

logger = logging.getLogger(__name__)

COMPANIES = "companies"
RUNS = "discovery_runs"

# Livelli di arricchimento ammessi: solo quelli senza dati personali di contatto.
# Esclusi di proposito: pec, shareholders, address (non serve), name.
ALLOWED_ENRICHMENT = {"start", "advanced"}

ALLOWED_STATUS = {"ATTIVA", "CESSATA", "REGISTRATA", "INATTIVA", "SOSPESA", "IN_ISCRIZIONE"}

# Codice fiscale di persona fisica: 16 caratteri alfanumerici.
_PERSON_TAX_CODE = re.compile(r"^[A-Z0-9]{16}$")


class OpenapiError(Exception):
    """Errore restituito da Openapi o configurazione non valida."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def is_mock() -> bool:
    return not settings.OPENAPI_COMPANY_TOKEN


def environment() -> str:
    if is_mock():
        return "mock"
    return "sandbox" if "test." in settings.OPENAPI_COMPANY_BASE else "production"


# ── Filtri ───────────────────────────────────────────────────────────────────

_FILTER_KEYS = {
    "atecoCode": str,
    "province": str,
    "townCode": str,
    "companyName": str,
    "minTurnover": int,
    "maxTurnover": int,
    "minEmployees": int,
    "maxEmployees": int,
    "legalFormCode": str,
    "activityStatus": str,
    "lat": float,
    "long": float,
    "radius": int,
}


def build_query(filters: dict) -> dict:
    """Filtri CRM → parametri query di /IT-search. Scarta chiavi sconosciute e vuote."""
    query: dict[str, Any] = {}
    for key, cast in _FILTER_KEYS.items():
        value = filters.get(key)
        if value is None or value == "":
            continue
        query[key] = cast(value)
    if "province" in query:
        query["province"] = query["province"].upper()
    status = query.get("activityStatus", "ATTIVA").upper()
    if status not in ALLOWED_STATUS:
        raise OpenapiError(f"activityStatus non valido: {status}", 400)
    query["activityStatus"] = status
    search_keys = set(query) - {"activityStatus"}
    if not search_keys:
        raise OpenapiError("Serve almeno un filtro di ricerca oltre allo stato", 400)
    return query


# ── Mapping (minimizzazione dei dati) ────────────────────────────────────────

def _ateco(raw: dict) -> tuple[Optional[str], Optional[str]]:
    cls = raw.get("atecoClassification") or {}
    for key in ("ateco2022", "ateco2007", "ateco"):
        a = cls.get(key) or {}
        if a.get("code"):
            return a.get("code"), a.get("description")
    return None, None


def map_company(raw: dict) -> dict:
    """
    Record Openapi → documento `companies`.

    Tiene solo dati d'impresa. Per le ditte individuali il codice fiscale è
    quello della persona: non viene salvato.
    """
    office = (raw.get("address") or {}).get("registeredOffice") or {}
    region = office.get("region") or {}
    ateco_code, ateco_desc = _ateco(raw)
    legal = raw.get("detailedLegalForm") or {}
    last = (raw.get("balanceSheets") or {}).get("last") or {}

    tax_code = (raw.get("taxCode") or "").upper()
    is_person = bool(_PERSON_TAX_CODE.match(tax_code))

    return {
        "openapiId": raw.get("id") or "",
        "vatCode": raw.get("vatCode") or "",
        "taxCode": None if is_person else (tax_code or None),
        "isSoleProprietorship": is_person,
        "companyName": raw.get("companyName") or "",
        "activityStatus": raw.get("activityStatus") or "",
        "atecoCode": ateco_code,
        "atecoDescription": ateco_desc,
        "legalForm": legal.get("description"),
        "legalFormCode": legal.get("code"),
        "cciaa": raw.get("cciaa"),
        "reaCode": raw.get("reaCode"),
        "registrationDate": raw.get("registrationDate"),
        "address": {
            "street": office.get("streetName"),
            "town": office.get("town"),
            "province": office.get("province"),
            "zipCode": office.get("zipCode"),
            "region": region.get("description"),
            "townCode": office.get("townCode"),
        },
        "employees": last.get("employees"),
        "turnover": last.get("turnover"),
        "balanceSheetYear": last.get("year"),
    }


# ── Mock ─────────────────────────────────────────────────────────────────────

_MOCK_COMPANIES = [
    {
        "id": "mock-co-1",
        "taxCode": "01234560871",
        "vatCode": "01234560871",
        "companyName": "STUDIO ASSOCIATO ROSSI E BIANCHI",
        "activityStatus": "ATTIVA",
        "atecoClassification": {"ateco2022": {"code": "692011", "description": "Servizi forniti da dottori commercialisti"}},
        "detailedLegalForm": {"code": "SS", "description": "SOCIETA' SEMPLICE"},
        "cciaa": "CT",
        "reaCode": "100001",
        "registrationDate": "2010-03-01",
        "address": {"registeredOffice": {"streetName": "VIA ETNEA 10", "town": "CATANIA", "province": "CT",
                                         "zipCode": "95124", "townCode": "C351", "region": {"description": "SICILIA"}}},
        "balanceSheets": {"last": {"year": 2024, "employees": 8, "turnover": 640000}},
        # Campi che il mapping deve scartare
        "pec": "studio@pec.example",
        "shareHolders": [{"name": "MARIO", "surname": "ROSSI", "taxCode": "RSSMRA70A01C351X"}],
    },
    {
        "id": "mock-co-2",
        "taxCode": "VRDLGU80A01C351Z",
        "vatCode": "05555550872",
        "companyName": "VERDI LUIGI",
        "activityStatus": "ATTIVA",
        "atecoClassification": {"ateco2022": {"code": "691010", "description": "Attività degli studi legali"}},
        "detailedLegalForm": {"code": "DI", "description": "IMPRESA INDIVIDUALE"},
        "cciaa": "CT",
        "address": {"registeredOffice": {"streetName": "CORSO ITALIA 5", "town": "CATANIA", "province": "CT",
                                         "zipCode": "95129", "region": {"description": "SICILIA"}}},
        "balanceSheets": {"last": {"year": 2024, "employees": 2, "turnover": None}},
    },
    {
        "id": "mock-co-3",
        "taxCode": "09876540159",
        "vatCode": "09876540159",
        "companyName": "PAGHE E LAVORO SRL",
        "activityStatus": "ATTIVA",
        "atecoClassification": {"ateco2022": {"code": "692013", "description": "Servizi forniti da consulenti del lavoro"}},
        "detailedLegalForm": {"code": "SR", "description": "SOCIETA' A RESPONSABILITA' LIMITATA"},
        "cciaa": "MI",
        "address": {"registeredOffice": {"streetName": "VIA TORINO 20", "town": "MILANO", "province": "MI",
                                         "zipCode": "20123", "region": {"description": "LOMBARDIA"}}},
        "balanceSheets": {"last": {"year": 2024, "employees": 25, "turnover": 2100000}},
    },
]


def _mock_search(query: dict) -> list[dict]:
    out = []
    for c in _MOCK_COMPANIES:
        office = c["address"]["registeredOffice"]
        code, _ = _ateco(c)
        if query.get("province") and office.get("province") != query["province"]:
            continue
        if query.get("atecoCode") and not (code or "").startswith(query["atecoCode"].replace(".", "")):
            continue
        if query.get("companyName") and query["companyName"].lower() not in c["companyName"].lower():
            continue
        employees = (c.get("balanceSheets") or {}).get("last", {}).get("employees")
        if query.get("minEmployees") is not None and (employees or 0) < query["minEmployees"]:
            continue
        if query.get("maxEmployees") is not None and (employees or 0) > query["maxEmployees"]:
            continue
        out.append(c)
    return out


# ── HTTP ─────────────────────────────────────────────────────────────────────

async def _get(params: dict) -> Any:
    """GET /IT-search. Ritorna il campo `data` oppure solleva OpenapiError."""
    async with httpx.AsyncClient(base_url=settings.OPENAPI_COMPANY_BASE, timeout=30) as client:
        resp = await client.get(
            "/IT-search",
            params=params,
            headers={"Authorization": f"Bearer {settings.OPENAPI_COMPANY_TOKEN}"},
        )
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code == 402:
        raise OpenapiError("Credito Openapi insufficiente", 402)
    if resp.status_code in (401, 403):
        raise OpenapiError("Token Openapi non valido o senza permessi", 502)
    if resp.status_code >= 400 or body.get("success") is False:
        msg = body.get("message") or f"HTTP {resp.status_code}"
        status = 400 if resp.status_code in (400, 406) else 502
        raise OpenapiError(f"Openapi: {msg}", status)
    return body.get("data")


def _parse_dry_run(data: Any) -> dict:
    """La risposta dryRun non è documentata nel dettaglio: lettura difensiva."""
    if isinstance(data, list):
        data = data[0] if data else {}
    if not isinstance(data, dict):
        return {"count": None, "requestCost": None}
    count = next((data[k] for k in ("count", "total", "records", "numberOfRecords") if k in data), None)
    cost = next((data[k] for k in ("requestCost", "price", "cost") if k in data), None)
    return {"count": count, "requestCost": cost}


# ── API pubblica del servizio ────────────────────────────────────────────────

async def count(filters: dict) -> dict:
    """Quante aziende corrispondono ai filtri. Con dryRun Openapi non addebita i record."""
    query = build_query(filters)
    if is_mock():
        return {"count": len(_mock_search(query)), "requestCost": 0, "mode": "mock", "query": query}
    data = await _get({**query, "dryRun": 1})
    return {**_parse_dry_run(data), "mode": environment(), "query": query}


async def discover(filters: dict, limit: int, enrichment: str, user_id: str) -> dict:
    """
    Cerca le aziende e le salva in `companies` (deduplica per P.IVA).
    Registra l'esecuzione in `discovery_runs`. Non crea lead.
    """
    if enrichment not in ALLOWED_ENRICHMENT:
        raise OpenapiError(f"dataEnrichment ammessi: {sorted(ALLOWED_ENRICHMENT)}", 400)
    max_limit = settings.OPENAPI_MAX_RECORDS_PER_RUN
    if limit < 1 or limit > max_limit:
        raise OpenapiError(f"limit deve essere tra 1 e {max_limit}", 400)
    query = build_query(filters)

    if is_mock():
        raw = _mock_search(query)[:limit]
    else:
        data = await _get({**query, "dataEnrichment": enrichment, "limit": limit})
        raw = data if isinstance(data, list) else []

    run_id = new_id()
    now = utcnow()
    env = environment()
    created = updated = skipped = 0
    for item in raw:
        company = map_company(item)
        if not company["vatCode"]:
            skipped += 1
            continue
        existing = await db[COMPANIES].find_one({"vatCode": company["vatCode"]})
        meta = {
            "dataSource": "openapi",
            "sourceEnv": env,
            "enrichment": enrichment,
            "lastDiscoveryRunId": run_id,
            "fetchedAt": now,
            "updatedAt": now,
        }
        if existing:
            await db[COMPANIES].update_one({"_id": existing["_id"]}, {"$set": {**company, **meta}})
            updated += 1
        else:
            await db[COMPANIES].insert_one({
                "_id": new_id(), **company, **meta,
                "firstDiscoveryRunId": run_id, "createdAt": now, "deletedAt": None,
            })
            created += 1

    run = {
        "_id": run_id,
        "source": "openapi",
        "sourceEnv": env,
        "query": query,
        "enrichment": enrichment,
        "limit": limit,
        "returned": len(raw),
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "createdBy": user_id,
        "createdAt": now,
    }
    await db[RUNS].insert_one(run)
    logger.info("openapi discovery %s: %s nuove, %s aggiornate (%s)", run_id, created, updated, env)
    return _to_dict(run)


async def list_companies(
    province: Optional[str] = None,
    ateco_prefix: Optional[str] = None,
    q: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> dict:
    filt: dict[str, Any] = {"deletedAt": None}
    if province:
        filt["address.province"] = province.upper()
    if ateco_prefix:
        filt["atecoCode"] = {"$regex": f"^{re.escape(ateco_prefix.replace('.', ''))}"}
    if q:
        filt["companyName"] = {"$regex": re.escape(q), "$options": "i"}
    limit = max(1, min(limit, 200))
    total = await db[COMPANIES].count_documents(filt)
    cursor = db[COMPANIES].find(filt).sort("companyName", 1).skip(max(0, skip)).limit(limit)
    items = [_to_dict(d) async for d in cursor]
    return {"items": items, "total": total, "skip": skip, "limit": limit}


async def get_company(company_id: str) -> Optional[dict]:
    doc = await db[COMPANIES].find_one({"_id": company_id, "deletedAt": None})
    return _to_dict(doc) if doc else None


async def list_runs(limit: int = 20) -> list[dict]:
    cursor = db[RUNS].find({}).sort("createdAt", -1).limit(max(1, min(limit, 100)))
    return [_to_dict(d) async for d in cursor]


def status() -> dict:
    return {
        "mode": environment(),
        "baseUrl": settings.OPENAPI_COMPANY_BASE,
        "maxRecordsPerRun": settings.OPENAPI_MAX_RECORDS_PER_RUN,
        "allowedEnrichment": sorted(ALLOWED_ENRICHMENT),
    }
