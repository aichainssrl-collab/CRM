"""
F7 — ricerca aziende tramite Openapi Company API (ADR-006).

Database sostituito da una collezione in memoria; le chiamate HTTP reali
sono simulate con httpx.MockTransport.
"""
import re
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.deps import require_admin, require_sales, UserRecord
from app.main import app
from app.services import openapi_company_service as svc

client = TestClient(app)
_SALES = UserRecord(uid="user_sales", role="sales", email="sales@test.com")
_ADMIN = UserRecord(uid="user_admin", role="admin", email="admin@test.com")


# ── DB in memoria (solo le operazioni usate dal servizio) ────────────────────

def _match(doc, filt):
    for key, cond in filt.items():
        value = doc
        for part in key.split("."):
            value = value.get(part) if isinstance(value, dict) else None
        if isinstance(cond, dict) and "$regex" in cond:
            flags = re.I if cond.get("$options") == "i" else 0
            if value is None or not re.search(cond["$regex"], value, flags):
                return False
        elif value != cond:
            return False
    return True


class _Cursor:
    def __init__(self, docs):
        self._docs = docs

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: d.get(key) or "", reverse=direction < 0)
        return self

    def skip(self, n):
        self._docs = self._docs[n:]
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __aiter__(self):
        self._it = iter(self._docs)
        return self

    async def __anext__(self):
        try:
            return dict(next(self._it))
        except StopIteration:
            raise StopAsyncIteration


class _Collection:
    def __init__(self):
        self.docs = []

    async def find_one(self, filt):
        return next((dict(d) for d in self.docs if _match(d, filt)), None)

    async def insert_one(self, doc):
        self.docs.append(dict(doc))

    async def update_one(self, filt, update):
        for d in self.docs:
            if _match(d, filt):
                d.update(update["$set"])
                return

    async def count_documents(self, filt):
        return sum(1 for d in self.docs if _match(d, filt))

    def find(self, filt):
        return _Cursor([dict(d) for d in self.docs if _match(d, filt)])


class _DB(dict):
    def __missing__(self, name):
        self[name] = _Collection()
        return self[name]


@pytest.fixture
def fake_db():
    fake = _DB()
    with patch.object(svc, "db", fake):
        yield fake


@pytest.fixture(autouse=True)
def auth():
    app.dependency_overrides[require_sales] = lambda: _SALES
    app.dependency_overrides[require_admin] = lambda: _ADMIN
    yield
    app.dependency_overrides.pop(require_sales, None)
    app.dependency_overrides.pop(require_admin, None)


@pytest.fixture
def live(monkeypatch):
    """Modalità live verso la sandbox con trasporto HTTP simulato."""
    monkeypatch.setattr(settings, "OPENAPI_COMPANY_TOKEN", "test-token")
    monkeypatch.setattr(settings, "OPENAPI_COMPANY_BASE", "https://test.company.openapi.com")
    calls = []
    state = {"handler": None}

    def transport(request: httpx.Request):
        calls.append(request)
        return state["handler"](request)

    real_client = httpx.AsyncClient

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(transport)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(svc.httpx, "AsyncClient", factory)
    return state, calls


# ── Mapping e minimizzazione ─────────────────────────────────────────────────

def test_map_company_drops_contacts_pec_and_shareholders():
    company = svc.map_company(svc._MOCK_COMPANIES[0])
    assert company["companyName"] == "STUDIO ASSOCIATO ROSSI E BIANCHI"
    assert company["vatCode"] == "01234560871"
    assert company["atecoCode"] == "692011"
    assert company["address"]["province"] == "CT"
    assert company["employees"] == 8
    flat = repr(company).lower()
    assert "pec" not in flat
    assert "shareholders" not in flat and "mario" not in flat


def test_map_company_sole_proprietorship_hides_personal_tax_code():
    company = svc.map_company(svc._MOCK_COMPANIES[1])
    assert company["isSoleProprietorship"] is True
    assert company["taxCode"] is None
    assert company["vatCode"] == "05555550872"


def test_map_company_prefers_ateco_2022():
    raw = {"atecoClassification": {"ateco": {"code": "621"}, "ateco2022": {"code": "6201", "description": "x"}}}
    assert svc.map_company(raw)["atecoCode"] == "6201"


# ── Filtri ───────────────────────────────────────────────────────────────────

def test_build_query_defaults_active_and_uppercases_province():
    q = svc.build_query({"province": "ct", "atecoCode": "6920", "unknown": "x", "townCode": ""})
    assert q == {"province": "CT", "atecoCode": "6920", "activityStatus": "ATTIVA"}


def test_build_query_requires_a_real_filter():
    with pytest.raises(svc.OpenapiError) as exc:
        svc.build_query({"activityStatus": "ATTIVA"})
    assert exc.value.status_code == 400


def test_build_query_rejects_bad_status():
    with pytest.raises(svc.OpenapiError):
        svc.build_query({"province": "CT", "activityStatus": "BOH"})


# ── Mock mode (nessuna chiave) ───────────────────────────────────────────────

def test_status_mock_by_default():
    resp = client.get("/api/v1/companies/discovery/status")
    assert resp.status_code == 200
    assert resp.json()["mode"] == "mock"
    assert resp.json()["allowedEnrichment"] == ["advanced", "start"]


def test_count_mock():
    resp = client.post("/api/v1/companies/discovery/count", json={"province": "CT"})
    assert resp.status_code == 200
    assert resp.json()["count"] == 2
    assert resp.json()["mode"] == "mock"


def test_count_without_filters_is_400():
    resp = client.post("/api/v1/companies/discovery/count", json={})
    assert resp.status_code == 400


def test_discover_mock_saves_and_dedupes(fake_db):
    body = {"filters": {"province": "CT"}, "limit": 10}
    first = client.post("/api/v1/companies/discovery/openapi", json=body)
    assert first.status_code == 200, first.text
    assert first.json()["created"] == 2 and first.json()["updated"] == 0
    assert first.json()["createdBy"] == "user_admin"

    second = client.post("/api/v1/companies/discovery/openapi", json=body).json()
    assert second["created"] == 0 and second["updated"] == 2
    assert len(fake_db["companies"].docs) == 2
    assert len(fake_db["discovery_runs"].docs) == 2

    doc = fake_db["companies"].docs[0]
    assert doc["dataSource"] == "openapi" and doc["sourceEnv"] == "mock"
    assert "email" not in doc and "pec" not in doc
    # Nessun lead creato
    assert "leads" not in fake_db


def test_discover_rejects_contact_enrichment(fake_db):
    resp = client.post(
        "/api/v1/companies/discovery/openapi",
        json={"filters": {"province": "CT"}, "enrichment": "pec"},
    )
    assert resp.status_code == 422


def test_discover_enforces_record_cap(fake_db, monkeypatch):
    monkeypatch.setattr(settings, "OPENAPI_MAX_RECORDS_PER_RUN", 5)
    resp = client.post("/api/v1/companies/discovery/openapi", json={"filters": {"province": "CT"}, "limit": 6})
    assert resp.status_code == 400


def test_discover_requires_admin():
    app.dependency_overrides.pop(require_admin, None)
    resp = client.post("/api/v1/companies/discovery/openapi", json={"filters": {"province": "CT"}})
    assert resp.status_code in (401, 403)


def test_list_and_get_companies(fake_db):
    client.post("/api/v1/companies/discovery/openapi", json={"filters": {"atecoCode": "69"}, "limit": 10})
    listed = client.get("/api/v1/companies", params={"province": "ct"}).json()
    assert listed["total"] == 2
    assert [c["companyName"] for c in listed["items"]] == ["STUDIO ASSOCIATO ROSSI E BIANCHI", "VERDI LUIGI"]

    by_ateco = client.get("/api/v1/companies", params={"ateco": "69.20"}).json()
    assert by_ateco["total"] == 2  # commercialisti CT + consulenti del lavoro MI

    company_id = listed["items"][0]["id"]
    assert client.get(f"/api/v1/companies/{company_id}").status_code == 200
    assert client.get("/api/v1/companies/missing").status_code == 404


# ── Live (sandbox simulata) ──────────────────────────────────────────────────

def test_count_live_uses_dry_run_and_bearer(live):
    state, calls = live
    state["handler"] = lambda r: httpx.Response(200, json={"success": True, "data": {"count": 1234, "requestCost": 0.01}})
    resp = client.post("/api/v1/companies/discovery/count", json={"province": "MI", "atecoCode": "6920"})
    assert resp.status_code == 200
    assert resp.json() == {
        "count": 1234, "requestCost": 0.01, "mode": "sandbox",
        "query": {"province": "MI", "atecoCode": "6920", "activityStatus": "ATTIVA"},
    }
    req = calls[0]
    assert req.url.host == "test.company.openapi.com" and req.url.path == "/IT-search"
    assert req.url.params["dryRun"] == "1"
    assert "dataEnrichment" not in req.url.params
    assert req.headers["authorization"] == "Bearer test-token"


def test_discover_live_sends_enrichment_and_limit(live, fake_db):
    state, calls = live
    state["handler"] = lambda r: httpx.Response(200, json={"success": True, "data": [svc._MOCK_COMPANIES[2]]})
    resp = client.post(
        "/api/v1/companies/discovery/openapi",
        json={"filters": {"province": "MI"}, "limit": 25, "enrichment": "advanced"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["created"] == 1 and resp.json()["sourceEnv"] == "sandbox"
    params = calls[0].url.params
    assert params["dataEnrichment"] == "advanced" and params["limit"] == "25"
    assert "dryRun" not in params


def test_live_insufficient_credit_is_402(live, fake_db):
    state, _ = live
    state["handler"] = lambda r: httpx.Response(402, json={"success": False, "message": "Insufficient Credit", "error": 610})
    resp = client.post("/api/v1/companies/discovery/openapi", json={"filters": {"province": "MI"}})
    assert resp.status_code == 402
    assert fake_db["discovery_runs"].docs == []


def test_live_bad_token_is_502(live):
    state, _ = live
    state["handler"] = lambda r: httpx.Response(401, json={"success": False, "message": "unauthorized"})
    resp = client.post("/api/v1/companies/discovery/count", json={"province": "MI"})
    assert resp.status_code == 502


def test_production_mode_when_base_is_not_sandbox(monkeypatch):
    monkeypatch.setattr(settings, "OPENAPI_COMPANY_TOKEN", "t")
    monkeypatch.setattr(settings, "OPENAPI_COMPANY_BASE", "https://company.openapi.com")
    assert svc.environment() == "production"
