"""
F4 — Controllo deterministico pre-invio (no AI): test per ogni regola.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services import pre_send_check as f4
from app.services.email_service import send_email_ex, CATEGORY_MARKETING, CATEGORY_SERVICE

FOOTER = (
    '<p><a href="https://x/unsubscribe?token=t">Disiscriviti</a></p>'
    "<p>AiChain Solutions<br>Catania, Italia</p>"
)
GOOD_BODY = f"<p>Ciao, ecco la nostra proposta.</p>{FOOTER}"


def _fake_db(lead=None):
    mock_db = MagicMock()
    mock_col = MagicMock()
    mock_col.find_one = AsyncMock(return_value=lead)
    mock_db.__getitem__ = MagicMock(return_value=mock_col)
    return mock_db


def _no_suppression():
    return patch(
        "app.services.suppression_service.is_suppressed",
        new_callable=AsyncMock, return_value=False,
    )


async def _check(body=GOOD_BODY, subject="Proposta", to="mario@studio.it", lead="any"):
    lead_doc = {"_id": "l1", "email": to} if lead == "any" else lead
    with patch.object(f4, "db", _fake_db(lead_doc)), _no_suppression():
        return await f4.check_email(to, subject, body)


# ── singole regole ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_merge_tag_unsubstituted_blocked():
    problems = await _check(body=f"<p>Ciao {{nome}}</p>{FOOTER}")
    assert any("tag di unione" in p for p in problems)
    problems = await _check(subject="Oggetto %FIRST_NAME%")
    assert any("tag di unione" in p for p in problems)


@pytest.mark.asyncio
async def test_forbidden_phrase_blocked():
    problems = await _check(body=f"<p>Offerta limitata! 100% gratis</p>{FOOTER}")
    assert any("frase vietata" in p for p in problems)


@pytest.mark.asyncio
async def test_subject_too_long_blocked():
    problems = await _check(subject="x" * 200)
    assert any("oggetto oltre" in p for p in problems)


@pytest.mark.asyncio
async def test_body_too_long_blocked():
    problems = await _check(body=f"<p>{'parola ' * 2000}</p>{FOOTER}")
    assert any("corpo oltre" in p for p in problems)


@pytest.mark.asyncio
async def test_too_many_links_blocked():
    links = " ".join(f'<a href="https://sito{i}.it/p">link</a>' for i in range(6))
    problems = await _check(body=f"<p>{links}</p>{FOOTER}")
    assert any("troppi link" in p for p in problems)


@pytest.mark.asyncio
async def test_unsubscribe_link_does_not_count():
    problems = await _check(body=f'<p><a href="https://a.it/x">cta</a></p>{FOOTER}')
    assert problems == []


@pytest.mark.asyncio
async def test_hidden_html_blocked():
    problems = await _check(body=f'<p style="display:none">testo nascosto</p>{FOOTER}')
    assert any("nascosto" in p for p in problems)


@pytest.mark.asyncio
async def test_suppressed_recipient_blocked():
    lead_doc = {"_id": "l1", "email": "mario@studio.it"}
    with patch.object(f4, "db", _fake_db(lead_doc)), patch(
        "app.services.suppression_service.is_suppressed",
        new_callable=AsyncMock, return_value=True,
    ):
        problems = await f4.check_email("mario@studio.it", "Proposta", GOOD_BODY)
    assert any("non contattare" in p for p in problems)


@pytest.mark.asyncio
async def test_no_lead_card_blocked():
    problems = await _check(lead=None)
    assert any("nessuna scheda lead" in p for p in problems)


@pytest.mark.asyncio
async def test_invalid_lead_email_blocked():
    problems = await _check(lead={"_id": "l1", "email": "mario@studio.it", "emailStatus": "invalid"})
    assert any("marcato invalid" in p for p in problems)


@pytest.mark.asyncio
async def test_missing_legal_footer_blocked():
    problems = await _check(body="<p>Ciao, bella proposta.</p>")
    assert any("footer mancante" in p for p in problems)


# ── esito complessivo ────────────────────────────────────────────

@pytest.mark.asyncio
async def test_valid_email_passes():
    problems = await _check()
    assert problems == []


@pytest.mark.asyncio
async def test_welcome_template_passes_f4():
    """Il template reale del welcome email deve superare il controllo."""
    from app.services.suppression_service import marketing_footer

    lead = {"email": "mario@studio.it", "firstName": "Mario"}
    body = (
        f"<p>Ciao {lead['firstName']},</p>"
        "<p>grazie per aver scaricato il nostro Playbook.</p>"
        '<p><a href="https://crm.aichainsolutions.net/downloads/aichain-playbook.pdf">Scarica Playbook</a></p>'
        '<p><a href="https://crm.aichainsolutions.net/forms/booking">prenota una demo</a></p>'
    ) + marketing_footer(lead["email"], source="welcome")

    problems = await _check(body=body, subject="Ecco il tuo AiChain Playbook", to=lead["email"])
    assert problems == [], f"Il template welcome viola F4: {problems}"


# ── integrazione con send_email_ex ───────────────────────────────

@pytest.mark.asyncio
async def test_marketing_blocked_by_f4_violations():
    with patch("app.services.email_service.is_suppressed", new_callable=AsyncMock, return_value=False), \
         patch("app.services.email_service.is_marketing_suspended", new_callable=AsyncMock, return_value=False), \
         patch("app.services.email_service.check_email", new_callable=AsyncMock) as mock_check:
        mock_check.return_value = ["tag di unione non sostituiti"]
        result = await send_email_ex("a@b.it", "Oggetto", "<p>{{nome}}</p>", category=CATEGORY_MARKETING)

    assert result["ok"] is False
    assert "F4" in result["error"]
    mock_check.assert_awaited_once()


@pytest.mark.asyncio
async def test_service_skips_f4():
    with patch("app.services.email_service.check_email", new_callable=AsyncMock) as mock_check:
        result = await send_email_ex("a@b.it", "Fattura 1", "<p>pdf</p>", category=CATEGORY_SERVICE)
    assert result["ok"] is True
    mock_check.assert_not_awaited()
