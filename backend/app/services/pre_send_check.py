"""
F4 — Controllo deterministico prima dell'invio (no AI).

Blocca l'email di marketing se trova:
- tag di unione non sostituiti (`{{nome}}`, `{firstName}`, `%NAME%`);
- frasi vietate (lista fissa);
- lunghezza oltre il limite (oggetto o corpo);
- troppi link;
- HTML con testo nascosto (adattamento del "corpo in HTML" di Harvey:
  qui le email sono HTML per design, si bloccano le tecniche di occultamento);
- destinatario in lista "non contattare" o senza scheda lead;
- footer legale mancante (ragione sociale, sede/P.IVA se configurate, opt-out).

Non si applica ai messaggi di servizio (fatture, proposte, notifiche).
"""
import re

from app.services.db_service import db

# Limiti (costanti deterministici, nessuna AI)
MAX_SUBJECT_LEN = 150
MAX_BODY_TEXT_LEN = 6000
# Harvey: 1 link. Qui le email di prodotto hanno più CTA: limite allargato,
# il link di disiscrizione del footer non viene contato.
MAX_BODY_LINKS = 3

MERGE_TAG_PATTERNS = [
    re.compile(r"\{\{[^{}]+\}\}"),      # {{nome}}
    re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}"),  # {firstName}
    re.compile(r"%[A-Z_]{2,}%"),        # %FIRST_NAME%
]

FORBIDDEN_PHRASES = [
    "guadagno garantito",
    "vincita assicurata",
    "100% gratis",
    "100% gratuito",
    "offerta limitata",
    "act now",
    "click here now",
    "make money",
    "risk-free",
    "congratulations you've won",
]

HIDDEN_HTML_PATTERNS = [
    re.compile(r"style\s*=\s*[\"'][^\"']*display\s*:\s*none", re.I),
    re.compile(r"style\s*=\s*[\"'][^\"']*visibility\s*:\s*hidden", re.I),
    re.compile(r"style\s*=\s*[\"'][^\"']*font-size\s*:\s*0", re.I),
    re.compile(r"<!--[^>]+-->", re.I),
]

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
UNSUBSCRIBE_MARKER = "disiscriv"  # "Disiscriviti" / "disiscrizione" nel footer


def _strip_html(html: str) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _count_body_links(html: str) -> int:
    """Link distinti nel corpo, escluso il footer di disiscrizione."""
    urls = {u.rstrip(".,);") for u in URL_RE.findall(html)}
    body_urls = {u for u in urls if "unsubscribe" not in u.lower()}
    return len(body_urls)


async def check_email(to: str, subject: str, html: str) -> list[str]:
    """
    Ritorna l'elenco delle violazioni F4 (vuoto = invio ammesso).

    Deterministico: nessun modello, solo regole fisse.
    """
    problems: list[str] = []

    # 1. Tag di unione non sostituiti
    for pattern in MERGE_TAG_PATTERNS:
        if pattern.search(subject or "") or pattern.search(html or ""):
            problems.append(f"tag di unione non sostituiti: {pattern.pattern}")
            break

    text = _strip_html(html or "")

    # 2. Frasi vietate
    haystack = f"{subject or ''} {text}".lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in haystack:
            problems.append(f"frase vietata: «{phrase}»")

    # 3. Lunghezza
    if len(subject or "") > MAX_SUBJECT_LEN:
        problems.append(f"oggetto oltre {MAX_SUBJECT_LEN} caratteri")
    if len(text) > MAX_BODY_TEXT_LEN:
        problems.append(f"corpo oltre {MAX_BODY_TEXT_LEN} caratteri")

    # 4. Troppi link
    links = _count_body_links(html or "")
    if links > MAX_BODY_LINKS:
        problems.append(f"troppi link nel corpo ({links} > {MAX_BODY_LINKS})")

    # 5. HTML con testo nascosto
    for pattern in HIDDEN_HTML_PATTERNS:
        if pattern.search(html or ""):
            problems.append("HTML con contenuto nascosto")
            break

    # 6. Destinatario: in suppression list o senza scheda lead
    from app.services.suppression_service import is_suppressed
    if await is_suppressed(to):
        problems.append("destinatario in lista «non contattare»")
    lead = await db["leads"].find_one({"email": to})
    if not lead:
        problems.append("nessuna scheda lead per il destinatario")
    elif lead.get("emailStatus") in ("invalid", "complained"):
        problems.append(f"indirizzo del lead marcato {lead['emailStatus']}")

    # 7. Footer legale (ragione sociale + opt-out; sede/P.IVA se configurate)
    from app.config import settings
    if settings.COMPANY_NAME not in (html or ""):
        problems.append("footer mancante: ragione sociale")
    if settings.COMPANY_ADDRESS and settings.COMPANY_ADDRESS not in (html or ""):
        problems.append("footer mancante: sede")
    if settings.COMPANY_VAT_ID and settings.COMPANY_VAT_ID not in (html or ""):
        problems.append("footer mancante: P.IVA")
    if UNSUBSCRIBE_MARKER not in (html or "").lower():
        problems.append("footer mancante: riga di opt-out")

    return problems
