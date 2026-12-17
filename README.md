# AiChain CRM

CRM B2B per AiChain Solutions — gestione lead, pipeline commerciale, email automation, analytics avanzate, marketing AI e CRM agent conversazionale.

> **[Ultima release: v2026.12.17](https://github.com/aichainssrl-collab/CRM/releases/tag/v2026.12.17)** — Bugfix completo (29/29), Design Audit, MCP Server

## Stack Tecnologico

| Layer | Tecnologia |
|---|---|
| **Backend** | Python 3.12, FastAPI, Motor (MongoDB async), Pydantic v2 |
| **Frontend** | Next.js 14 (App Router), shadcn/ui, Tailwind CSS, TanStack Query, next-themes |
| **Database** | MongoDB (Docker locale / Atlas produzione) |
| **Auth** | Firebase Auth (JWT verification lato backend) |
| **Email** | Resend API (EU server) |
| **LLM** | litellm multi-provider (OpenAI, Anthropic, Gemini, Ollama, custom OpenAI-compatible) |
| **MCP** | Model Context Protocol server (24 tool CRUD per Claude e client AI) |

## Novità v2026.12.17

### 🎨 Design Audit completo
- **Dark mode** — toggle chiaro/scuro nella sidebar, WCAG AA compliance
- **Token semantici** — zero colori hardcodati, palette unificata
- **Tabelle** — scroll orizzontale su 9 tabelle, nessuna sovrapposizione testo
- **Accessibilità** — testo minimo 12px, contrasto AA, media query prefers-reduced-motion

### 🔧 MCP Server (Model Context Protocol)
- **24 tool** per Claude Desktop e client AI: leads, deals, task, attività, utenti, prodotti, ricerca globale, statistiche
- **Date relative** — `+3d`, `+1w`, `+2h`, `+30m` nei workflow e task
- **Integrato nell'agent** — tool-calling LLM routing tramite MCP
- Configurazione pronta per Claude Desktop (`mcp-server/claude_desktop_config.json`)

### 🤖 CRM Agent potenziato
- **LLM-first** — le domande vanno al modello, i comandi al parser regex
- **Ricerca scored** — `_find_lead` con punteggio per pertinenza, zero risultati casuali
- **Markdown rendering** — risposte formattate con tabelle, liste, grassetto
- **Anti-enumeration** — password reset risponde sempre "email inviata"

### ⚙️ Workflow automation
- **Date relative** — `dueDate: "+3d"` (3 giorni, `+1w`, `+2h`, `+30m`)
- **Trigger a data** — `date_reached` con `scheduledFor`, scheduler ogni 5 min
- **Condizioni email** — `email_responded` / `email_not_responded`
- **Trigger completi** — `lead_created` da tutti i percorsi, `proposal_accepted`, `task_completed`
- **Invio email reale** — azione workflow collegata a Resend

## Stato Progetto

| | |
|---|---|
| **Fasi** | 3–20 complete · Agent platform A–G |
| **Test** | 87 frontend (Vitest) + 22 MCP (Node.js) + 422 backend (pytest) |
| **Bug** | 29/29 risolti ([BUGLOG.md](BUGLOG.md)) |
| **Router API** | 30 |
| **Sezioni frontend** | 21 (it/en) + toggle dark mode |
| **MCP Server** | 24 tool, 22/22 test |
| **Deploy prod** | Cloud Build → Cloud Run (trigger su push `main`) |

Ultima verifica: 2026-12-17 · `e3dac32`

> ⚠️ La configurazione di deploy ha problemi aperti. Prima di usare le sequenze su dati esistenti, controllare le vecchie iscrizioni. Inoltre **gli invii a freddo sono bloccati**. Dettagli e prossimi passi: [Stato del progetto](docs/wiki/07_Stato_Progetto.md).

### Moduli consegnati

- **Core CRM**: Leads, Deals/Pipeline, Tasks, Activities, Bookings, Calendar, Users
- **Commercial**: Products, Proposals, Invoices, Workflows, Email Sequences, Email Templates
- **Content & Marketing**: Content library, Marketing agent, Meta Ads, Apollo.io, Bulk-enrich, Competitors, Auto-monitor
- **Comms**: WhatsApp/Inbox, Notifications, Export, Reports narrativi
- **Compliance**: GDPR (export, erase, consents append-only)
- **CRM Agent (A–G)**: chat, tool (create/update lead, deals, tasks…), config goal/soul/rules, skills stile Claude, goals auto-update, knowledge search, planner multi-step, azioni approvate
- **MCP Server**: 24 tool per integrazione con Claude Desktop e client AI
- **PDF**: fpdf2 (proposte, fatture, executive brief)

## Avvio con Docker (consigliato)

Serve solo Docker. Dettagli: [ADR-003](docs/wiki/04_ADRs/003_Docker_Compose_Locale.md).

```bash
cp .env.example .env              # solo se .env non esiste; inserire i valori Firebase per il login
docker compose up -d --build      # avvia MongoDB, backend e frontend
docker compose run --rm seed      # solo al primo avvio: utenti e dati di esempio
docker compose ps                 # i tre servizi devono essere "healthy"
docker compose logs -f backend    # log
docker compose down               # ferma tutto e conserva i dati (con -v li CANCELLA)
```

Dopo una modifica al codice o alle variabili `NEXT_PUBLIC_*`, usare di nuovo `--build`. I dati sono separati da quelli del container `mongodb-crm`.

**Login senza credenziali Firebase (solo locale):** aggiungere `-f docker-compose.yml -f docker-compose.local-auth.yml` subito dopo `docker compose` in tutti i comandi. Poi eseguire `run --rm create-admin` per scegliere la password di `admin@aichain.it`. ⚠️ Mai in produzione: vedi [ADR-004](docs/wiki/04_ADRs/004_Login_Locale_Emulatore.md).

## MCP Server per Claude

Il CRM include un server [Model Context Protocol](https://modelcontextprotocol.io/) per integrare Claude Desktop e altri client AI.

### Configurazione Claude Desktop

Aggiungi a `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "crm-aichain": {
      "command": "node",
      "args": ["percorso/a/CRM/mcp-server/index.js"],
      "env": {
        "MONGODB_URI": "mongodb://localhost:27017",
        "MONGODB_DB_NAME": "crm-aichain-db"
      }
    }
  }
}
```

### Tool disponibili (24)

| Categoria | Tool |
|---|---|
| **Leads** | `list_leads`, `get_lead`, `create_lead`, `update_lead`, `delete_lead` |
| **Deals** | `list_deals`, `get_deal`, `create_deal`, `update_deal`, `delete_deal` |
| **Tasks** | `list_tasks`, `get_task`, `create_task`, `update_task`, `complete_task`, `delete_task` |
| **Attività** | `list_activities`, `create_activity` |
| **Utenti** | `list_users` |
| **Prodotti** | `list_products`, `get_product`, `create_product` |
| **Ricerca** | `crm_search`, `crm_stats` |

## Avvio manuale (sviluppo)

```bash
# 1. MongoDB
docker start mongodb-crm
# oppure:
docker run -d --name mongodb-crm -p 27017:27017 -e MONGO_INITDB_DATABASE=crm-aichain-db mongo:7

# 2. Backend (terminale 1)
cd backend
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8088 --reload

# 3. Frontend (terminale 2)
cd frontend
npm run dev

# 4. Seed dati (primo avvio)
cd backend
python seed_local.py
python init_db.py
```

**URLs:**
- CRM: http://localhost:3000
- API Docs: http://localhost:8088/docs (solo con `DEBUG=true`; con Docker usare `/openapi.json`)
- Health: http://localhost:8088/api/health

**LLM locale agent:** server OpenAI-compatible su `http://localhost:1235/v1` (es. Bionic). Il model id con `/` (tipo `nvidia/nemotron-3-nano-4b`) viene prefissato automaticamente con `openai/` per litellm.

## Struttura Progetto

```
CRM-AICHAIN/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI app + middleware
│   │   ├── config.py             # Settings da env
│   │   ├── deps.py               # Auth dependencies
│   │   ├── middleware.py         # Security headers
│   │   ├── routers/              # 30 router API
│   │   ├── services/             # Business logic + MCP client
│   │   ├── schemas/              # Pydantic models
│   │   └── tasks/                # Cloud Tasks handlers
│   ├── mcp-server/               # MCP server (tool per Claude)
│   ├── tests/                    # 422 test (pytest)
│   ├── init_db.py                # MongoDB indexes
│   └── seed_local.py             # Dev seed data
├── frontend/
│   ├── app/[locale]/crm/         # CRM pages (it/en)
│   ├── components/crm/           # Business components + ThemeToggle + McpSettingsCard
│   ├── components/ui/            # shadcn/ui
│   ├── hooks/                    # React Query hooks
│   ├── lib/                      # API client, auth, export
│   └── messages/                 # i18n (it/en)
├── mcp-server/                   # MCP server standalone (per Claude Desktop)
└── docs/wiki/                    # Documentazione progetto
```

## API Endpoints Principali

| Modulo | Endpoint | Descrizione |
|---|---|---|
| **Auth** | `/api/v1/auth/` | Firebase JWT verification |
| **Leads** | `/api/v1/leads/` | CRUD, import CSV/Excel, soft delete, search/filtri |
| **Deals** | `/api/v1/deals/` | Pipeline commerciale |
| **Tasks** | `/api/v1/tasks/` | Attività assegnate, reminder email |
| **Activities** | `/api/v1/leads/{id}/activities` | Timeline lead (append-only) |
| **GDPR** | `/api/v1/gdpr/` | Export, erase, consents |
| **Dashboard** | `/api/v1/dashboard/metrics` | KPI, scadenze, task reminder |
| **Analytics** | `/api/v1/analytics/` | Funnel, velocity, forecast, cohorts |
| **Reports** | `/api/v1/reports/` | Report narrativi, send via email |
| **Products** | `/api/v1/products/` | Catalogo prodotti |
| **Proposals** | `/api/v1/proposals/` | Proposte commerciali + PDF (totali one_time/recurring separati) |
| **Invoices** | `/api/v1/invoices/` | Fatture + PDF |
| **Workflows** | `/api/v1/workflows/` | Automazioni (date relative, trigger a data, condizioni email) |
| **Email Sequences** | `/api/v1/email-sequences/` | Drip campaigns |
| **Email Templates** | `/api/v1/email-templates/` | Template email |
| **Content** | `/api/v1/content/` | Content library |
| **Marketing** | `/api/v1/marketing/` | Marketing agent, content gen, insights |
| **CRM Agent** | `/api/v1/agent/` | Chat, tools, config, skills, goals, health |
| **Apollo** | `/api/v1/apollo/` | Lead enrichment Apollo.io |
| **Competitors** | `/api/v1/competitors/` | Monitoraggio competitor |
| **WhatsApp** | `/api/v1/whatsapp/` | Inbox e invii |
| **Notifications** | `/api/v1/notifications/` | In-app, activity feed, search |
| **Export** | `/api/v1/export/` | CSV export leads/deals/contacts |
| **Bookings** | `/api/v1/bookings/` | Prenotazioni demo |
| **Users** | `/api/v1/users/` | Team e ruoli |

## Testing

```bash
# Frontend (87 test)
cd frontend && npx vitest run

# MCP server (22 test)
cd mcp-server && node test.js

# Backend (422 test)
cd backend && python -m pytest tests/ -v
```

## Ambiente

Variabili d'ambiente in `backend/.env`:

```env
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=crm-aichain-db
FIREBASE_PROJECT_ID=level-facility-479122-u4
GOOGLE_APPLICATION_CREDENTIALS_JSON={"type":"service_account",...}
RESEND_API_KEY=re_...
EMAIL_FROM=noreply@aichainsolutions.net
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
ALLOWED_ORIGINS=["http://localhost:3000"]
DEBUG=true
```

## Sicurezza

- Firebase Auth JWT verification su ogni endpoint protetto
- Security headers (HSTS, CSP, X-Frame-Options, X-Content-Type-Options)
- Rate limiting su endpoint pubblici
- Error handler safe in produzione (DEBUG=false)
- Soft delete su leads/deals
- Activities e gdpr_consents append-only
- GDPR: export dati, cancellazione, audit trail
- Regex su input utente con `re.escape` (no ReDoS)
- Anti-enumeration su password reset
- Blocco invii a email segnaposto nelle sequenze

## Deploy

Cloud Run via Cloud Build (`cloudbuild.yaml`). Trigger automatico su push a `main`. Vedi `docs/deploy-cloud-run.md`.

---

© AiChain Solutions — Catania, Italia
