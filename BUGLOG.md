# CRM AIchain – Buglog

Aggiornato 17/12/2026. Priorità: P1 blocca l'uso, P2 workaround manuale, P3 fastidio. Effort: S <2h, M mezza giornata, L >1 giorno.

**Stato: 29/29 bug risolti. Zero aperti.**

| ID | Area | Bug/limite | Impatto | Stato | Priorità | Effort |
|---|---|---|---|---|---|---|
| CRM-01 | Pipeline | Deal con fase fuori dalle 6 colonne invisibile nel Kanban | Deal "spariti" | ✅ `DealStage` Literal in `schemas/deal.py` | P2 | S |
| CRM-02 | Pipeline | `expectedCloseDate` non accettato dal backend | Data chiusura non mostrata | ✅ Alias `model_validator` in `schemas/deal.py` | P3 | S |
| CRM-03 | MCP | MCP usava fasi diverse dalla UI | Deal fuori colonne | ✅ Enum allineato con `negotiation` | P2 | S |
| CRM-04 | Task | /crm/tasks mostra solo task assegnati all'utente loggato | Pagina task vuota | ✅ Dati + MCP corretti | P2 | S |
| CRM-05 | Task | Nessun task interno senza lead | Task interni non gestibili | ✅ `leadId: Optional[str]` in `schemas/task.py` | P3 | S |
| CRM-06 | Task | Nessun commento sui task | Contesto solo nella timeline | ✅ Campo `comments[]` in `schemas/task.py` | P3 | M |
| CRM-07 | Prospect | /crm/apollo non leggeva i lead importati | Sezione Prospect vuota | ✅ Mergiato in main | P2 | M |
| CRM-08 | Prospect | `APOLLO_API_KEY` vuota | Ricerca Apollo inutilizzabile | ✅ Avviso chiaro nei risultati mock | P3 | S |
| CRM-09 | Lead | Email segnaposto `@placeholder` in sequenze | Invii a indirizzi finti | ✅ Blocco invii in `_send_step` | P2 | S |
| CRM-10 | Deal | Niente righe prodotto sul deal | Valore scollegato dal catalogo | ✅ Campo `items[]` con `DealLineItem` | P3 | M |
| CRM-11 | Prodotti | Nessun campo unità/quantità/prezzo | Info scritte a mano | ✅ `billingType` (one_time/recurring) sulle righe | P3 | M |
| CRM-12 | Prodotti | MCP senza comandi prodotti | Inserimenti solo via DB/UI | ✅ `list_products`, `get_product`, `create_product` | P3 | S |
| CRM-13 | Proposte | Totale somma ricorrenti e una tantum | Totali fuorvianti | ✅ `subtotalOneTime` + `subtotalRecurring` separati | P2 | M |
| CRM-14 | Proposte | IVA sempre calcolata | PDF con IVA non dovuta | ✅ `taxRate: 0` per IVA esclusa | P3 | S |
| CRM-15 | Proposte | "Invia" spedisce senza conferma | Invii accidentali | ✅ Conferma `confirmSend` prima dell'invio | P1 | S |
| CRM-16 | Workflow | Nessuna data relativa (G+3, G+7) | Sequenze a giorni impossibili | ✅ Date relative `+3d/+1w/+2h/+30m` | P1 | M |
| CRM-17 | Workflow | Nessuna condizione "se risponde / se non risponde" | Rami manuali | ✅ Ops `email_responded`/`email_not_responded` | P2 | L |
| CRM-18 | Workflow | Nessun trigger a data | Follow-up solo manuali | ✅ Trigger `date_reached` + `scheduledFor` + scheduler | P2 | M |
| CRM-19 | Workflow | Trigger "lead creato" solo da create_lead | Workflow inbound non partono | ✅ Trigger da agent + MCP dispatch | P1 | M |
| CRM-20 | Workflow | Trigger "proposta accettata"/"task completato" mai emessi | Workflow non partono | ✅ Trigger emessi da `mark_accepted` e `complete_task` | P2 | M |
| CRM-21 | Workflow | Task su trigger deal ha `leadId` = deal id | Task scollegato dal lead | ✅ Usa `entity.leadId` per trigger deal | P2 | S |
| CRM-22 | Workflow | "Invia email" era mock | Falsa sicurezza | ✅ Invio reale via Resend | P3 | M |
| CRM-23 | Automazioni | Task automatici su lead già lavorati | Task duplicati | ✅ Limitati a `status: "new"` | P3 | S |
| CRM-24 | Task | Stati incoerenti (`open` vs `pending`) | Task visibili solo in "Tutti" | ✅ Workflow usa `open` come il backend | P2 | S |
| CRM-25 | Task | Completamento non imposta `status` | Task non compaiono in "Completati" | ✅ `TaskItem.tsx` imposta `status` + `completedAt` | P2 | S |
| CRM-26 | Pipeline | Deal con valore `null` mostra "0,00 €" | Deal sembrano a 0€ | ✅ `value != null && value > 0` in `KanbanCard.tsx` | P3 | S |
| CRM-27 | Lead | Contatori `taskCount`/`activityCount` non aggiornati | Numeri errati | ✅ MCP `create_task` aggiorna `taskCount` | P3 | S |
| CRM-28 | Proposte | Numero proposta duplicato dopo cancellazione | Numeri PROP duplicati | ✅ Conteggio totale incluse cancellate | P2 | S |
| CRM-29 | Prospect | Import inutilizzato `ApolloProspect` | Lint rosso | ✅ Import rimosso | P3 | S |

## Fix dettagliati

### Backend (`backend/app/`)
- `schemas/deal.py`: `DealStage` Literal, alias `expectedCloseDate`, `items[]` con `DealLineItem`
- `schemas/task.py`: `leadId` opzionale, `status`, `comments[]`, `TaskComment`
- `services/proposal_service.py`: `subtotalOneTime`/`subtotalRecurring` separati, `_next_number()` conta tutti
- `services/workflow_service.py`: trigger `date_reached`, `scheduledFor`, date relative `+3d/+1w`, `email_responded`/`email_not_responded`, `send_email` reale via Resend
- `services/task_service.py`: trigger `task_completed` emesso
- `services/agent_workflows.py`: task auto solo per lead `status: "new"`
- `services/email_sequence_service.py`: blocco invii a `@placeholder`
- `services/calendar_service.py`: `_iso()` con timezone UTC esplicito
- `services/agent_tools_phase_b.py`: `list_proposals` con fallback deal in proposta
- `services/apollo_service.py`: `warning` field nei risultati mock
- `config.py`: `SCHEDULER_WORKFLOWS_INTERVAL`

### MCP server (`backend/mcp-server/`, `mcp-server/`)
- 21 tool CRUD + 3 tool prodotti (`list_products`, `get_product`, `create_product`)
- Date relative (`+3d`, `+1w`, `+2h`, `+30m`) con `parseDate()`
- Enum deal completo con `negotiation`
- `create_task` aggiorna `taskCount` sul lead

### Frontend (`frontend/`)
- `app/layout.tsx`: `ThemeProvider` da `next-themes`
- `components/crm/ThemeToggle.tsx`: toggle chiaro/scuro
- `components/crm/AppSidebar.tsx`: toggle tema nel menu utente
- `components/ui/sonner.tsx`: toast segue il tema
- `components/crm/LeadTable.tsx`: `min-w-[1050px]` + `truncate`
- `components/crm/KanbanCard.tsx`: `value != null && value > 0`
- `components/crm/TaskItem.tsx`: `status` + `completedAt` al toggle
- `components/crm/McpSettingsCard.tsx`: colori semantici
- `app/[locale]/(auth)/login/page.tsx`: anti-enumeration forgot-password
- `app/[locale]/crm/proposals/page.tsx`: conferma `confirmSend`
- `app/[locale]/crm/calendar/page.tsx`: token semantici, timezone fix
- 9 tabelle: `min-w-[Npx]` + `truncate` (leads, apollo, analytics, reports ×2, MetaAds, ImportedProspects, user-admin, products)
- 97× `text-[8-11px]` → `text-xs` in 15 file
- `tailwind.config.ts`: radius `var(--radius)`, `input_height: 32px`, rimosso `fontSize` custom
- `globals.css`: dark mode AA (warning L=0.52, destructive L=0.55, success L=0.52)
- `messages/it.json`/`en.json`: `confirmSend`, traduzioni MCP
