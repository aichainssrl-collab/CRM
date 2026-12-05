"""
P7 — L'arricchimento non deve mai accedere a LinkedIn.

La decisione del progetto è "nessuna automazione su LinkedIn" (viola i suoi
termini). Il codice attuale fa scraping di profili e pagine aziendali con
StealthyFetcher, e può partire in automatico alla creazione di un lead.
"""
import sys
import types
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import enrichment_service


class _FakePage:
    """Pagina minima compatibile con l'interfaccia usata da enrichment_service."""

    def __init__(self, html: str):
        self.content = html

    def find(self, selector):
        return None

    def find_all(self, selector):
        return []


class _RecordingFetcher:
    """Registra ogni URL richiesto e ritorna una pagina finta."""

    urls: list[str] = []

    def __init__(self, **kwargs):
        pass

    def get(self, url, **kwargs):
        _RecordingFetcher.urls.append(url)
        return _FakePage(
            '<html lang="it"><body>Siamo una software house con 40 dipendenti. '
            '<a href="https://www.linkedin.com/company/acme-spa/">LinkedIn</a>'
            "</body></html>"
        )


@pytest.fixture
def fetch_env(monkeypatch):
    """Inietta un fetcher finto e disabilita reale/rete."""
    _RecordingFetcher.urls = []

    fake_scrapling = types.ModuleType("scrapling")
    fake_scrapling.Fetcher = _RecordingFetcher
    fake_scrapling.StealthyFetcher = _RecordingFetcher
    monkeypatch.setitem(sys.modules, "scrapling", fake_scrapling)

    monkeypatch.setattr(enrichment_service, "_is_robots_allowed", lambda url: True)
    monkeypatch.setattr(
        enrichment_service, "_rate_limit", AsyncMock()
    )

    mock_col = MagicMock()
    mock_col.find_one = AsyncMock(return_value=_lead_doc())
    mock_col.update_one = AsyncMock()
    mock_db = MagicMock()
    mock_db.__getitem__ = MagicMock(return_value=mock_col)
    monkeypatch.setattr(enrichment_service, "db", mock_db)
    return mock_col


def _lead_doc() -> dict:
    return {
        "_id": "lead-1",
        "email": "mario@studiolegale-rossi.it",
        "firstName": "Mario",
        "lastName": "Rossi",
        "linkedinUrl": "https://www.linkedin.com/in/mario-rossi/",
        "customFields": {
            "companyLinkedinUrl": "https://www.linkedin.com/company/studio-rossi/",
        },
        "deletedAt": None,
    }


@pytest.mark.asyncio
async def test_enrich_never_fetches_linkedin(fetch_env):
    """P7: nessuna richiesta verso linkedin.com, nemmeno con URL LinkedIn nel lead."""
    service = enrichment_service.EnrichmentService()
    await service.enrich("lead-1")

    linkedin_calls = [u for u in _RecordingFetcher.urls if "linkedin.com" in u]
    assert linkedin_calls == [], f"P7: scraping di LinkedIn ancora presente: {linkedin_calls}"
    assert _RecordingFetcher.urls, "il test non ha intercettato alcuna richiesta: seam errato?"


@pytest.mark.asyncio
async def test_enrich_still_scrapes_company_website(fetch_env):
    """Rimosso LinkedIn, l'arricchimento dal sito aziendale deve restare."""
    service = enrichment_service.EnrichmentService()
    updates = await service.enrich("lead-1")

    assert any("studiolegale-rossi.it" in u for u in _RecordingFetcher.urls)
    call_payload = fetch_env.update_one.call_args[0][1]["$set"]
    assert "enrichedAt" in call_payload


def test_no_stealthy_fetcher_in_enrichment():
    """StealthyFetcher (anti-detection) serviva solo per LinkedIn: non deve restare."""
    source = (
        __import__("pathlib").Path(enrichment_service.__file__).read_text(encoding="utf-8")
    )
    assert "StealthyFetcher" not in source
    assert "_scrape_linkedin" not in source
