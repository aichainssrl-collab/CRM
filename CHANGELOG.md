# Changelog

Tutte le modifiche significative di AiChain CRM. Il formato segue [Keep a Changelog](https://keepachangelog.com/it/1.1.0/).

## [v2026.12.17] — 2026-12-17

### 🐛 Bugfix (29/29 risolti)

#### P1 — Bloccanti
- **CRM-15**: Aggiunta conferma `confirmSend` prima di inviare proposte al cliente via email
- **CRM-16**: Date relative nei workflow — `dueDate: "+3d"`, `+1w`, `+2h`, `+30m`
- **CRM-19**: Trigger `lead_created` emesso da tutti i percorsi (form, import, agent, MCP)
- **CRM-21**: Task workflow usa `entity.leadId` per trigger deal, non l'id del deal

#### P2
- **CRM-01**: Validazione fase deal con `DealStage` Literal (new, contacted, qualified, proposal, negotiation, won, lost)
- **CRM-02**: Alias `expectedCloseDate` → `expectedClose` in `schemas/deal.py`
- **CRM-03**: Enum deal MCP allineato con la UI (aggiunto `negotiation`)
- **CRM-09**: Blocco invii a email segnaposto (`@placeholder`, `.invalid`) nelle sequenze
- **CRM-13**: Totali proposta separati — `subtotalOneTime` e `subtotalRecurring` (es. 24.500€ + 3.600€/anno)
- **CRM-17**: Condizioni workflow `email_responded` / `email_not_responded`
- **CRM-18**: Trigger `date_reached` con campo `scheduledFor` + scheduler ogni 5 minuti
- **CRM-20**: Trigger `proposal_accepted` e `task_completed` emessi dal codice
- **CRM-24**: Stati task standardizzati — workflow usa `open` come il backend
- **CRM-25**: Completamento task imposta `status: "completed"` oltre a `completedAt`
- **CRM-28**: Numeri proposta univoci — conteggio totale incluse cancellate

#### P3
- **CRM-05**: `leadId` opzionale nei task (task interni senza lead)
- **CRM-06**: Campo `comments[]` sui task (schema `TaskComment`)
- **CRM-08**: Avviso chiaro nei risultati Apollo mock ("APOLLO_API_KEY non configurata")
- **CRM-10**: Campo `items[]` con `DealLineItem` sui deal (righe prodotto)
- **CRM-11**: Campo `billingType` (one_time/recurring) sulle righe prodotto
- **CRM-12**: Comandi prodotti nel MCP — `list_products`, `get_product`, `create_product`
- **CRM-14**: `taxRate: 0` per IVA esclusa nelle proposte
- **CRM-22**: Azione workflow "Invia email" invio reale via Resend (prima era mock)
- **CRM-23**: Task automatici limitati a lead con `status: "new"`
- **CRM-26**: Deal con valore `null` non mostra "0,00 €" nella card Kanban
- **CRM-27**: Contatore `taskCount` aggiornato dal MCP `create_task`
- **CRM-29**: Rimosso import `ApolloProspect` inutilizzato

### 🎨 Design Audit (vs Linear / Notion / Stripe / Intercom)

#### Dark Mode
- `next-themes` ThemeProvider in `layout.tsx` (default light, `enableSystem`)
- Toggle chiaro/scuro nella sidebar (menu utente, icona sole/luna)
- Toast Sonner segue il tema dinamicamente
- Badge dark mode conformi WCAG AA (warning L=0.52, destructive L=0.55, success L=0.52)

#### Colori e Token
- Zero colori palette hardcodati — tutti token semantici (`bg-info`, `bg-success`, `bg-warning`, `bg-primary`)
- Calendar con token semantici (prima `bg-blue-500/emerald-500/amber-500/violet-500`)
- McpSettingsCard con token semantici (prima `bg-green-500/red-500/yellow-500`)

#### Tipografia
- 97 occorrenze `text-[8px]/[9px]/[10px]/[11px]` → `text-xs` (12px minimo) in 15 file
- Rimossi 10 token `fontSize` custom inutilizzati da `tailwind.config.ts`

#### Layout e Tabelle
- Radius unificato: `tailwind.config.ts` consuma `var(--radius)` (prima rem hardcoded)
- `input_height` allineato a 32px (`h-8`)
- 9 tabelle con `min-w-[Npx]` + `truncate` per scroll orizzontale:
  - LeadTable (1050px), Apollo (800px), Analytics (650px)
  - Reports ×2 (500px/400px), MetaAdsPanel (900px), ImportedProspects (750px), user-admin (550px), products
- `overflow-hidden` → `overflow-auto` su wrapper LeadTable
- `bg-white` → `bg-card` su iframe preview email (dark mode)

### 🔧 MCP Server

- **24 tool** (21 CRUD + 3 prodotti) per Claude Desktop e client AI
- **Date relative** — `parseDate()` con supporto `+3d`, `+1w`, `+2h`, `+30m`
- **Enum deal completo** — `negotiation` aggiunto
- **`create_task`** aggiorna `taskCount` sul lead collegato
- **`list_proposals`** fallback a deal in fase proposta quando `proposals` è vuoto
- **Configurazione Claude Desktop** — `claude_desktop_config.json` pronto all'uso
- **Integrato nell'agent** — tool-calling routing via `mcp_client.py`

### 🤖 CRM Agent

- **LLM-first routing** — domande (`?`, "come", "quali"…) → LLM, comandi → parser regex
- **Ricerca scored** — `_find_lead` con punteggio per pertinenza (email=100, nome=80, azienda=20)
- **Soglia minima** — match con punteggio < 15 → "nessun lead trovato" (zero risultati casuali)
- **Fallback migliorato** — solo nomi/email estratti, mai l'intero messaggio come query
- **Markdown rendering** — `react-markdown` + `remark-gfm` nella chat agent
- **Pulizia risposte** — rimosse notifiche goal/skill dalla risposta utente
- **Timeout LLM** — 45s → 180s per modelli locali

### 📅 Calendario

- **Colori semantici** — token `bg-info/success/warning/primary`
- **Timezone-safe** — `_iso()` aggiunge `+00:00` esplicito alle date ISO
- **Workflow dueDate** — `_parse_date()` converte stringhe in datetime BSON
- **Grafica migliorata** — celle rounded-lg, hover shadow, icona oggi, badge colorati

### 🔐 Sicurezza

- **Anti-enumeration** — password reset risponde sempre "email inviata" anche per email inesistenti
- **Blocco email segnaposto** — sequenze saltano `@placeholder` e `.invalid`
- **Conferma invio proposte** — dialog prima di spedire al cliente

### 🧪 Test

- **Frontend**: 87/87 test passati (18 file)
- **MCP server**: 22/22 test passati
- **TypeScript**: zero errori
- **API test**: CRM-02, 05, 13, 20, 25, 28 verificati end-to-end

---

## [v2026.12.16] — 2026-12-16

### ✨ Features
- MCP Server iniziale (21 tool CRUD)
- Skill `awesome-design-md` installata (134 design system)
- Dashboard LLM agent con `mimo-v2.6-pro`

### 🐛 Bugfix
- Password reset Firebase Auth (creazione utente emulatore)
- Agente LLM-first con scored lead lookup

---

*Per i dettagli completi vedere [BUGLOG.md](BUGLOG.md)*
