# 03 Tech Stack

## Frontend
- **Framework**: Next.js 14 (App Router)
- **Linguaggio**: TypeScript
- **Styling**: Tailwind CSS v3 + shadcn/ui design tokens (oklch color palette)
- **Design System**: Charter-inspired — navy primario, sfondo perla, card bianche
- **Componenti UI**: shadcn/ui (base-ui/react internamente) — **obbligatorio per tutti i componenti UI**
- **Data Fetching**: TanStack React Query v5
- **Form**: react-hook-form (`zod` non è tra le dipendenze)
- **Lingue**: next-intl (italiano e inglese)
- **Grafici**: recharts
- **Test**: Vitest + Testing Library
- **Auth**: Firebase Auth SDK (Client) — solo per ottenere il JWT

## Backend
- **Framework**: FastAPI (Python 3.12)
- **Linguaggio**: Python
- **Validazione**: Pydantic v2
- **Database Driver**: motor (MongoDB Async)
- **Auth**: firebase-admin SDK — verifica JWT, non usa Firestore
- **LLM**: litellm (più provider, anche locali)
- **Scraping**: Scrapling + Playwright; per LinkedIn vedi P7 in [[07_Stato_Progetto]]
- **PDF**: fpdf2
- **Import Excel**: openpyxl
- **Rate limiting**: slowapi
- **Test**: pytest, pytest-asyncio
- **Porta**: 8088 (sviluppo locale)

## Database

### MongoDB
- **Driver**: motor (async)
- **Database name**: `crm-aichain-db`
- **Sviluppo locale**: Docker — `mongodb://localhost:27017`
- **Produzione**: MongoDB Atlas (o istanza self-hosted)

#### Avvio locale

```bash
# Prima installazione
docker run -d --name mongodb-crm -p 27017:27017 mongo:7
docker update --restart unless-stopped mongodb-crm

# Avvio normale
docker start mongodb-crm
```

> ⚠️ **Importante**: Firebase Auth è usato SOLO per l'autenticazione JWT.
> Tutti i dati applicativi (utenti, lead, deal, task) sono in MongoDB, non in Firestore.

## Auth
- **Firebase Auth**: emissione e verifica token JWT
- **Flusso**: Client ottiene JWT da Firebase → invia con ogni request → Backend verifica con firebase-admin → cerca utente in MongoDB `users` collection → se non trovato: 403

## Cloud & DevOps
- **Cloud**: Google Cloud Platform (europe-west1)
- **Container**: Docker Compose in locale (frontend, backend e MongoDB), vedi [[04_ADRs/003_Docker_Compose_Locale|ADR-003]]. Per il login locale: emulatore Firebase Auth (`firebase-tools` 15.35.0), vedi [[04_ADRs/004_Login_Locale_Emulatore|ADR-004]]
- **CI**: GitHub Actions (pytest, TypeScript, Vitest; non esegue `next build`)
- **Deploy**: Cloud Build → Artifact Registry EU → Cloud Run. Prima di usarlo, risolvere P5 in [[07_Stato_Progetto]]
- **Email**: Resend API (server EU), **solo per destinatari con opt-in: vietato il cold outreach**
- **Storage**: Firebase Storage (europe-west1)
