# 02 Architecture

Il sistema segue un'architettura **Client-Server** con un frontend Single Page Application (SSR/SSG via Next.js) e un backend API RESTful.

## Frontend (Next.js)
- Applicazione React basata su Next.js (App Router).
- Gestione dello stato e fetching dei dati con **React Query** (TanStack Query).
- Componenti UI basati su **shadcn/ui** e Tailwind CSS.
- Chiamate API autenticate usando `axios` e token JWT di Firebase passati come Bearer token.

## Backend (FastAPI)
- API REST scritta in Python con **FastAPI**.
- Architettura divisa in layer:
  - `routers/`: Controller che definiscono gli endpoint API.
  - `services/`: Business logic e interazione con il database.
  - `schemas/`: Modelli Pydantic per validazione di input e output.
  - `models/`: Modelli dati (quando applicabile).
- **Rate Limiting** configurato tramite `slowapi`.
- **Autenticazione**: Dependency FastAPI (`app/deps.py`) che verifica i token Firebase e popola `UserRecord`.

## Sicurezza e Autenticazione (⚠️ Firebase vs MongoDB)
**ATTENZIONE:** Il sistema adotta un modello ibrido molto specifico che separa l'identità dai dati.
1. **Firebase Authentication**: È usato *esclusivamente* per la generazione dei token JWT e la verifica dell'identità.
2. **MongoDB**: Contiene i profili utente reali, i ruoli e **tutti** i dati dell'applicazione.

La dependency FastAPI (`app/deps.py`) prende il token da Firebase, ne verifica la firma (per capire l'UID) ma poi interroga **sempre e solo MongoDB** per ottenere le autorizzazioni, i ruoli e lo stato dell'utente. 
*Non tentare mai di usare Firestore o il DB di Firebase per memorizzare dati.*

## Database (MongoDB)
- Database NoSQL per la flessibilità dei dati (Lead, Form, GDPR log, Activities).
- La comunicazione avviene tramite `motor` (driver asincrono MongoDB), in `app/services/db_service.py`. Alcuni servizi usano direttamente `db[...]`.
- `_to_dict` trasforma `_id` in `id`: dopo la conversione usare sempre `id`.
- `utcnow()` include il fuso orario, ma il client Motor attuale restituisce date senza fuso. Prima di confrontarle, aggiungere UTC come fa `_as_utc` in `email_sequence_service.py`.

## Infrastruttura Cloud (GCP/Firebase)
- **Firebase Auth**: Gestione identità utenti.
- **GCP Cloud Tasks**: codice presente in `app/utils/cloud_tasks.py` e `app/tasks/handlers.py`; configurazione reale su GCP non verificata. Senza client, `enqueue_task` restituisce `True` ma non esegue nulla.
- **Cloud Scheduler**: l'handler delle sequenze esiste, ma negli script di infrastruttura non è stato trovato un job che lo richiami.

## Invio email
- Gli invii a Resend passano da `send_email` o `send_email_ex` in `email_service.py`. Senza una chiave reale, l'invio è simulato.
- Gli step delle sequenze vanno inviati **solo** con `_deliver_step`, che rilegge stato e opt-out, evita i doppi invii e gestisce i tentativi. Le iscrizioni vanno modificate con `_update_enrollment` (aggiornamento atomico), senza riscrivere l'intero oggetto.
- Oggi non esistono un controllo comune degli opt-out, webhook Resend o lettura delle risposte.
- Le approvazioni in `agent_governance.py` riguardano solo i tool dell'agente, non le sequenze.
- L'azione `send_email` dei workflow è un placeholder.
- **Le email a freddo sono bloccate:** vedi i vincoli in [[07_Stato_Progetto]].
