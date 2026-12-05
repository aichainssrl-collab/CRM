"""
Disiscrizione pubblica (F1) — link presente nel footer delle email marketing.

Nessuna autenticazione: il token firmato identifica il destinatario.
"""
from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.services.suppression_service import (
    add_suppression,
    verify_unsubscribe_token,
    REASON_UNSUBSCRIBED,
)
from app.services.email_sequence_service import unsubscribe_enrollment, EnrollmentConflictError

router = APIRouter()

_PAGE = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Disiscrizione — AiChain Solutions</title>
<style>
  body {{ font-family: Georgia, serif; background: #f7f7fa; color: #1a1a2e;
         display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
  .card {{ background: #fff; border-radius: 12px; padding: 40px 36px; max-width: 460px;
           box-shadow: 0 4px 24px rgba(26,26,46,.08); text-align: center; }}
  h1 {{ font-size: 22px; margin: 0 0 12px; }}
  p {{ font-size: 15px; line-height: 1.6; color: #444; }}
</style>
</head>
<body><div class="card">{body}</div></body>
</html>"""


def _ok_page() -> str:
    return _PAGE.format(body=(
        "<h1>Disiscrizione confermata</h1>"
        "<p>Non riceverai più email promozionali da AiChain Solutions. "
        "Le comunicazioni di servizio (ad esempio documenti già richiesti) "
        "possono ancora raggiungerti.</p>"
    ))


def _error_page() -> str:
    return _PAGE.format(body=(
        "<h1>Link non valido</h1>"
        "<p>Il link di disiscrizione è scaduto o non è corretto. "
        "Scrivi a info@aichainsolutions.net per essere rimosso dalla lista.</p>"
    ))


@router.get("/unsubscribe", response_class=HTMLResponse)
async def unsubscribe(token: str = ""):
    payload = verify_unsubscribe_token(token)
    if not payload or not payload.get("e"):
        return HTMLResponse(_error_page(), status_code=400)

    email = payload["e"]
    await add_suppression(
        email,
        reason=REASON_UNSUBSCRIBED,
        source=payload.get("s") or "unsubscribe_link",
        lead_id="",
    )

    enrollment_id = payload.get("enr")
    if enrollment_id:
        seq_id = (payload.get("s") or "").removeprefix("sequence:")
        if seq_id:
            try:
                await unsubscribe_enrollment(seq_id, enrollment_id)
            except EnrollmentConflictError:
                pass  # già disiscritta

    return HTMLResponse(_ok_page())
