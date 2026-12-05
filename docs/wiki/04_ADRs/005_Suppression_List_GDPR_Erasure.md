# ADR-005: Lista "non contattare" e conservazione minima dopo la cancellazione GDPR

## Status
Accepted.

## Date
2026-12-05

## Context
L'opt-out esisteva solo come stato `unsubscribed` sulle singole iscrizioni alle sequenze, e funzionava solo perché l'email restava scritta nell'iscrizione (`leadEmail`) — cioè proprio il dato che una cancellazione GDPR dovrebbe rimuovere (problema P9). Serviva una lista "non contattare" globale (F1) che valesse per ogni invio marketing e che sopravvivesse alla cancellazione del lead.

Vincoli: gli invii di servizio (fatture, proposte, report) non devono essere bloccati da un opt-out marketing; i punti di invio sono molti e sparsi in router, servizi e agent.

## Decision
1. **Collezione `suppression_list`**, un documento per indirizzo, con `emailHash` (SHA-256 dell'email normalizzata) come chiave unica, più `email` opzionale, `reason`, `source`, `leadId`, `createdAt`.
2. **Controllo comune in `send_email_ex`**, unico punto di invio. Il parametro `category` distingue `marketing` (bloccato se il contatto è in lista) da `service` (mai bloccato). **Il default è `marketing`**: ogni invio di servizio deve dichiararlo esplicitamente, così un invio marketing dimenticato non salta il controllo.
3. **Conservazione minima dopo la cancellazione GDPR:** `gdpr_erase` inserisce l'indirizzo nella lista con `keep_email=False`. Resta solo l'hash, sufficiente a bloccare nuovi invii marketing allo stesso indirizzo senza conservare l'indirizzo stesso. L'ottica è quella dell'Art. 17(3)(e) (uso del dato minimo per la tutela dei diritti dell'interessato).
4. **Disiscrizione del destinatario:** link con token HMAC (`UNSUBSCRIBE_SECRET`) nel footer delle email marketing verso `/api/v1/public/unsubscribe`, pagina HTML pubblica senza autenticazione. Una disiscrizione da sequenza vale come opt-out globale.
5. **Rimozione:** solo API admin (`/api/v1/suppression`), con reintroduzione dell'indirizzo in chiaro per le voci non cancellate via GDPR.

## Alternatives Considered
- **Campo `doNotContact` sul lead:** non sopravvive alla cancellazione del lead e non copre i lead ricreati con la stessa email.
- **Conservare l'email in chiaro nella lista:** più comodo per gli amministratori, ma è un dato personale in più da proteggere; l'hash basta per il matching.
- **Controllo ad ogni call site:** ripetibile e dimenticabile; un solo choke point è verificabile con un test.

## Consequences
- Ogni nuovo invio email deve passare da `send_email_ex` con la `category` corretta: un bypass del choke point salta il controllo.
- I messaggi WhatsApp passano da un controllo separato per `leadId` (l'indirizzo email non è noto nelle conversazioni).
- `UNSUBSCRIBE_SECRET` e `PUBLIC_BASE_URL` vanno impostati in produzione; con il default di sviluppo i link non sono validi tra riavvii se la secret cambia.
- Restano da fare (F1 completa): riconoscimento dell'opt-out nelle risposte testuali (F15), audit della rimozione dalla lista, UI di amministrazione.
- Dopo una cancellazione GDPR i documenti fiscali (`invoices`, `proposals`, `documents`) restano intatti per obbligo di legge (Art. 17(3)(b)); la scelta è documentata in `gdpr_service.py`.
