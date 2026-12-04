# ADR-003: Docker Compose per l'intero progetto in locale

## Status
Accepted. Estende l'ADR-002, che resta valido per chi avvia backend e frontend senza Docker.

## Date
2026-12-01

## Context
Il vecchio `docker-compose.yml` avviava gli emulatori Firestore e Firebase Auth, ma non MongoDB, che è il database reale. Anche il collegamento tra frontend e backend non era corretto. Serviva un modo per avviare tutto il progetto senza installare Python e Node.

## Decision
`docker compose up -d --build` avvia `mongodb`, `backend` e `frontend`. Ogni servizio aspetta che quello da cui dipende sia `healthy`.

- **Dati:** sono salvati nel volume `aichain-crm_mongodb_data`. `docker compose down` li conserva; **`docker compose down -v` li cancella**.
- **Rete:** MongoDB non ha password e non pubblica porte. Frontend (`3000`) e backend (`8088`) sono raggiungibili solo da questo PC.
- **Sicurezza:** il Compose imposta sempre `DEBUG=false` e il MongoDB locale, anche se `.env` contiene valori diversi. Senza `RESEND_API_KEY` le email sono simulate.
- **Indirizzi del frontend:** Next.js fissa durante la build i `rewrites` e le variabili `NEXT_PUBLIC_*`. `BACKEND_URL` e `NEXT_PUBLIC_API_URL` sono quindi argomenti di build. Dopo una modifica serve `--build`.
- **Login:** usa un progetto Firebase reale, configurato in `.env`. Senza credenziali si può usare il login locale descritto nell'[[004_Login_Locale_Emulatore|ADR-004]].
- **Dati di esempio:** si caricano su richiesta con `docker compose run --rm seed`.

## Alternatives Considered
- **Emulatore Firebase Auth:** non richiede credenziali, ma servono la modalità sviluppo del frontend e utenti con gli stessi UID di MongoDB. Aggiunto poi in un file separato con l'ADR-004.
- **Server di sviluppo con aggiornamento automatico:** comodo per programmare, ma diverso dalle immagini di produzione. Per lo sviluppo quotidiano resta l'avvio manuale.

## Consequences
- Basta Docker, e in locale si usano gli stessi Dockerfile della produzione.
- Le modifiche al codice richiedono una nuova build.
- L'immagine del backend è grande (circa 3,9 GB), anche per Chromium e le sue dipendenze.
- Il volume è separato dal container `mongodb-crm` dell'ADR-002: i dati non vengono condivisi né copiati.
- Con `DEBUG=false` la pagina Swagger `/docs` resta vuota, perché la CSP blocca i suoi script. Lo schema su `/openapi.json` funziona.
