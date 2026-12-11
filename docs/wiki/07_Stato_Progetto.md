# 07 Stato del progetto

> **Verificato il:** 2026-12-01 · **Commit:** `ef89687` (`main`, allineato a `origin/main`)
> **Modifiche successive:** P1–P4 corretti; progetto avviabile con Docker Compose; login locale con emulatore; F1 (lista "non contattare") e P9 (cancellazione GDPR completa) implementati; P5 (deploy/DEBUG), P6 (firma webhook WhatsApp), P7 (scraping LinkedIn rimosso), P8 (conferma agente verificata dal server), P10 (testo consensi coerente), P18 (form booking/assessment) risolti; F2 (rimbalzi e reclami), F4 (controllo pre-invio), F14 (outbox con approvazione) e F15 (gestione risposte) implementate con relative UI; **F16** (gestione appuntamenti e agenda, fuori dalla roadmap lead-gen) implementata; P13 (pianificazione sequenze e promemoria) risolto, `enqueue_task` con esecuzione locale senza Cloud Tasks e P11 (job email-sequence), P12 (arricchimento), P14 (segreti deploy) e P17 (recupero password dalla login) risolti — vedi sezione 3. Corretto anche un errore di build: le costanti di consenso esportate dalle page dei form non sono un campo valido per le page Next (rimosso `export`).
>
> Questa pagina fotografa lo stato del progetto. Se contraddice un vecchio elenco di task, vale questa pagina. Se contraddice il codice, vale il codice: aggiornare la pagina.

## Come è stata fatta la verifica

- **Eseguito:** la CI GitHub sul commit `ef89687` è verde ([run 46722583465](https://github.com/aichainssrl-collab/CRM/actions/runs/46722583465)). Backend: **394 test** superati. Frontend: controllo TypeScript e **29 test** (8 file) superati.
- **Riprodotto e corretto:** P1–P4, su un MongoDB 7 temporaneo. Dopo la correzione passano tutti i **422 test backend** (394 già presenti e 28 nuovi), eseguiti in un container locale.
- **Letto nel codice, non riprodotto:** i problemi ancora aperti della sezione 3, salvo diversa indicazione.
- **Docker verificato:** build di backend e frontend (compreso `next build`), servizi `healthy`, proxy dal frontend al backend, caricamento dei dati di esempio, dati conservati dopo `down` e `up`, pagina di login nel browser. Le API senza un token valido rispondono 401 o 403. Vedi [[04_ADRs/003_Docker_Compose_Locale|ADR-003]].
- **Login locale verificato con l'emulatore:** creazione dell'account e cambio password, accesso dalla pagina di login, dashboard, API riservate agli admin e account conservato dopo `down` e `up`. Vedi [[04_ADRs/004_Login_Locale_Emulatore|ADR-004]].
- **Non verificato:** login con il Firebase reale, pagine interne diverse dalla dashboard, invio dei form e stato reale di GCP, Atlas, Resend e Firebase. La CI non esegue `next build`.
- **Test delle sequenze:** `test_email_sequence_service.py` esegue il servizio su un MongoDB reale e simula solo l'invio. Usa `TEST_MONGODB_URI` (default `mongodb://127.0.0.1:27017`) e un database temporaneo. Senza MongoDB i test vengono saltati; con la variabile `CI` impostata, invece, falliscono. Nella pipeline Cloud Build non c'è MongoDB.

## 1. Cosa c'è

| Area | Stato |
|---|---|
| Backend | 30 moduli router, API sotto `/api/v1`, handler interni sotto `/tasks/handlers` |
| Frontend | 21 sezioni CRM più la dashboard, in italiano e inglese; form pubblici. La pagina report (`crm/reports`) ha KPI, grafici, generazione selettiva (funnel/velocity/performance/forecast/narrativa), invio email e **vista dettaglio** dei report salvati |
| CRM | Lead, deal, task, attività, calendario, appuntamenti (agenda), prenotazioni, utenti. Pagina lead con selezione multipla e azioni di massa: arricchimento, eliminazione, **assegnazione referente** e **cambio stato pipeline**. Calendario mese con legenda completa (task, demo, deal, appuntamenti), orari, link all'agenda e alle pagine di gestione. Impostazioni con cambio/reset password (tab Sicurezza) e stato sistema (tab Integrazioni: bounce rate e sospensione marketing F2, scheduler P13) |
| Commerciale | Prodotti, proposte e fatture (PDF), workflow, sequenze e template email |
| Marketing | Contenuti, agente marketing, Meta Ads, Apollo (mock senza chiave), competitor |
| Comunicazioni | Inbox WhatsApp (mock senza credenziali), notifiche. **Non esiste un'inbox email** |
| Agente CRM | Fasi A–G: chat, tool, memoria, obiettivi, skill, approvazioni, metriche. Vedi [[../crm-agent-documentazione\|CRM Agent]] |
| Deploy | Configurazione Cloud Run presente. Secondo il README la produzione è in pausa (non verificato su GCP) |

L'azione `send_email` dei workflow è solo un placeholder: scrive un log e non invia nulla.

## 2. Roadmap lead generation (F1–F15)

La roadmap [[06_Lead_Generation_Roadmap]] è una **proposta**. F1 è parziale; F2 e F4 sono complete; il resto non lo è.

| Funzione | Stato | Cosa esiste oggi |
|---|---|---|
| F1 Lista "non contattare" | 🟡 | Collezione `suppression_list` (hash dell'email), controllo comune prima di ogni invio marketing (`send_email_ex` distingue `marketing`/`service`), link di disiscrizione nelle email e endpoint pubblico, API CRM di gestione. L'opt-out nelle risposte testuali è riconosciuto da F15. Manca la UI di amministrazione. Vedi [[04_ADRs/005_Suppression_List_GDPR_Erasure|ADR-005]] |
| F2 Rimbalzi e reclami | ✅ | Webhook Resend firmato (Svix, fail closed): rimbalzo permanente → suppression + invii fermati; reclamo → opt-out immediato + notifica; bounce rate > 3% → invii marketing sospesi. `POST /api/v1/webhooks/resend`, stato/sblocco su `/api/v1/bounces`. Serve `RESEND_WEBHOOK_SECRET` |
| F3 Verifica email | ❌ | Solo controllo del formato |
| F4 Controllo pre-invio | ✅ | `pre_send_check.check_email` al choke point marketing: tag di unione, frasi vietate, lunghezza, link, testo nascosto, destinatario non valido, footer legale. Solo `category=marketing`. Adattamenti rispetto a Harvey documentati nella [[06_Lead_Generation_Roadmap]] |
| F5 Warmup e tetti | ❌ | Solo il limite di 50 email al giorno per utente dell'agente; non vale per sequenze e altri invii |
| F6 Base giuridica | 🟡 | Consensi dei form e nota `legitimate_interest` negli import Apollo. Mancano i campi sul lead; CSV, Excel e creazione manuale non registrano nulla |
| F7 Fonte gratuita di aziende | ❌ | — |
| F8 Arricchimento esteso | 🟡 | Home page, tecnologie e dimensione. Mancano P.IVA, PEC, sede e pagine contatti/team |
| F9 Segnali con prova | ❌ | Solo campi sul lead, senza storico né fonte |
| F10 Liste target | 🟡 | Segmenti e filtri salvati; mancano segnali e motivo scritto |
| F11 Skill di vendita | 🟡 | Esiste il sistema di skill modificabili; mancano le quattro skill previste |
| F12 Umanizzatore italiano | ❌ | — |
| F13 LinkedIn senza automazione | ❌ | Manca il flusso previsto (bozze manuali). Lo scraping di LinkedIn è stato rimosso (P7 risolto) |
| F14 Outbox | ✅ | Outbox per le sequenze: ogni step va approvato una email alla volta con contesto del lead; `requiresApproval` di default `true`, solo l'admin può passare all'invio automatico per sequenza. API `/api/v1/outbox` + pagina `crm/outbox` con revisione una-alla-volta, pannello contesto e tasti rapidi (A approva, E modifica, R rifiuta, J/K naviga). Le decisioni finiscono nell'audit log |
| F15 Gestione risposte | ✅ | Webhook Resend `email.received` (stessa firma Svix di F2, fail closed): la risposta viene classificata in modo deterministico (interessato / obiezione / non ora / opt-out / fuori ufficio / rimbalzo / altro), registrata in `email_replies` e ferma subito le sequenze del mittente (le auto-reply "fuori ufficio" e i rimbalzi mettono solo in pausa). Opt-out nel testo → suppression globale (F1) + notifica admin. Richiesta di prezzo/contratto → task + notifica al team (passaggio a umano). Le email in outbox in attesa di approvazione per quel contatto vengono annullate. API `GET /api/v1/email-replies` + pagina `crm/email-replies` (lista con filtri per classificazione, dettaglio, link al lead). Manca un'unica inbox email + WhatsApp |

**Vincoli tecnici:**
- `LeadBase.email` è obbligatorio. Prima di F7 va deciso come salvare le aziende trovate senza email (entità separata o email facoltativa). Non usare email finte.
- I punti di invio sono molti (sequenze, agente, form, prenotazioni, proposte, fatture, report, promemoria). Il controllo F1/F4 deve stare in un punto comune e distinguere **marketing** da **servizio**: un opt-out marketing non deve bloccare, per esempio, una fattura.

## 3. Problemi aperti

Rilevati leggendo il codice. Prima di ogni correzione, scrivere un test che riproduca il problema.

### ✅ Risolti: sequenze email (2026-12-01)

| ID | Correzione |
|---|---|
| P1 | L'invio viene registrato in `email_sends` con `enrollmentId`. Una nuova iscrizione dopo il completamento riceve quindi tutti gli step |
| P2 | Le date lette da MongoDB vengono trattate come UTC prima del confronto. La correzione riguarda solo le sequenze: il client Motor non è cambiato |
| P3 | `unsubscribed` è definitivo **nella singola sequenza**, anche se il lead viene ricreato con la stessa email. Iscrizione, pausa e ripresa non ammesse restituiscono **409**. Una sequenza inattiva non invia. Lo stato viene riletto prima di ogni invio e gli aggiornamenti atomici non sovrascrivono una disiscrizione |
| P4 | Se l'invio fallisce, lo step resta lo stesso e si riprova dopo 1 ora. Dopo 3 tentativi l'iscrizione va in pausa. La [chiave di idempotenza Resend](https://resend.com/docs/dashboard/emails/idempotency-keys) evita i doppi invii per 24 ore |

Corretti anche: l'errore con i lead senza azienda, il nome "None None", il blocco di tutta l'elaborazione per un singolo errore e la pausa non salvata quando il lead non esiste più.

**Da sapere:**
- ⚠️ **Dati precedenti alla correzione:** per P1, il primo step può essere stato inviato senza essere registrato. Prima di eseguire `process-due` su un database esistente, controllare e mettere in pausa le iscrizioni `active` senza un invio in `email_sends`. Altrimenti **il primo step può essere inviato di nuovo**.
- `process-due` va eseguito almeno ogni ora, così i tentativi restano entro le 24 ore della chiave. Ora lo fa lo scheduler in-process (P13 risolto, vedi sotto).
- L'opt-out globale vale per tutti gli invii marketing con F1 (`suppression_list`); il riconoscimento dell'opt-out nelle risposte testuali resta in F15.

### ✅ Risolti: F1 lista "non contattare" e P9 cancellazione GDPR (2026-12-05)

| ID | Correzione |
|---|---|
| F1 | Collezione `suppression_list` con hash dell'indirizzo. `send_email_ex` blocca gli invii **marketing** ai contatti in lista; le comunicazioni di servizio (fatture, proposte, report) passano. Link di disiscrizione firmato nel footer delle email marketing + pagina pubblica `/api/v1/public/unsubscribe`. La disiscrizione da una sequenza è un opt-out globale. API CRM su `/api/v1/suppression` (lista, check, inserimento, rimozione). Anche l'invio WhatsApp a un contatto in lista viene bloccato. Decisioni in [[04_ADRs/005_Suppression_List_GDPR_Erasure|ADR-005]] |
| P9 | `gdpr_erase` anonimizza anche iscrizioni (l'email in chiaro viene rimossa e l'iscrizione va in `unsubscribed`), `email_sends`, attività, task, note dei deal, form, prenotazioni, slot, conversazioni e messaggi WhatsApp, notifiche, feed, audit log e tracce dell'agente (sessioni, run, memoria, approvazioni, export CSV). L'export Art. 20 copre le stesse collezioni. Dopo la cancellazione resta **solo l'hash dell'email** in `suppression_list`, così l'opt-out continua a valere senza conservare l'indirizzo. Restano intatti per obbligo di legge: `gdpr_consents`, `invoices`, `proposals`, `documents`. La cancellazione registra anche `grantedBy` (utente che l'ha eseguita) |

**Da sapere su F1:**
- Il default di `category` in `send_email`/`send_email_ex` è `marketing`: un invio di servizio deve dichiararlo esplicitamente.
- La rimozione dalla lista è possibile via API admin, ma **non genera ancora un log di audit** (previsto da F1).
- `UNSUBSCRIBE_SECRET` va impostata in produzione (default solo per sviluppo) e `PUBLIC_BASE_URL` deve puntare al dominio pubblico.

### ✅ Risolti: P5 deploy/DEBUG e P6 webhook WhatsApp (2026-12-05)

| ID | Correzione |
|---|---|
| P5 | Tutti gli script di deploy (`cloudbuild.yaml`, `cloudbuild-frontend.yaml`, `scripts/deploy.sh`) usano `--update-env-vars` invece di `--set-env-vars`: gli aggiornamenti successivi non eliminano più `DEBUG=false` né le altre variabili. Il default di `DEBUG` in `config.py` è ora **`False`** (senza configurazione esplicita gli handler interni non accettano token Bearer qualunque). Dopo ogni deploy un controllo legge le variabili del servizio e **fa fallire la pipeline se `DEBUG=true`**. Test di regressione in `tests/test_deploy_safety.py`. |
| P6 | Il webhook WhatsApp pubblico verifica `X-Hub-Signature-256` (HMAC-SHA256 dell'App Secret Meta sul corpo esatto della richiesta, confronto timing-safe). **Fail closed:** senza `WHATSAPP_APP_SECRET` configurata o senza firma valida la richiesta è rifiutata con 403. Test in `tests/test_webhook_signature.py`. |

**Da sapere su P5/P6:**
- In locale, per testare gli handler interni senza OIDC, impostare `DEBUG=true` esplicitamente nel proprio `.env`.
- Per ricevere messaggi WhatsApp in arrivo va impostata `WHATSAPP_APP_SECRET` (App Secret della app Meta); con la variabile vuota il webhook resta chiuso.

### ✅ Risolti: P7 scraping di LinkedIn (2026-12-05)

| ID | Correzione |
|---|---|
| P7 | Rimossi da `enrichment_service.py` lo scraping del profilo LinkedIn personale e della pagina aziendale (`StealthyFetcher`). L'arricchimento usa **solo il sito aziendale** del dominio email. L'eventuale link LinkedIn pubblicato sul sito viene salvato come riferimento (`customFields.companyLinkedinUrl`) ma **non viene mai seguito**: decisione "nessuna automazione su LinkedIn" rispettata. Test di regressione in `tests/test_enrichment_service.py` (nessuna richiesta verso linkedin.com e assenza di `StealthyFetcher` nel codice). |

**Da sapere su P7:** il campo `linkedinUrl` sul lead resta (dati inseriti a mano o da Apollo), come riferimento per l'utente. Nessun flusso automatico lo apre.

### ✅ Risolti: P8 conferma dell'agente verificata dal server (2026-12-05)

| ID | Correzione |
|---|---|
| P8 | Il flag `confirm` negli argomenti del tool-call **non conta più**: viene rimosso all'ingresso di `run_tool`, perché il modello può impostarlo da solo. L'esecuzione dei tool sensibili (`send_email`, `send_whatsapp`, `delete_lead`, `delete_deal`, `mark_invoice`) avviene solo con `approved=True`, flag impostato **dal server** esclusivamente dall'endpoint `/approvals/{id}/decision` dopo che un utente autenticato ha approvato la richiesta pendente. Rimossi `confirm` dagli schema dei tool dati al modello (per `send_whatsapp` era persino obbligatorio) e aggiornati prompt e messaggi: la conferma avviene dall'area Approvazioni. Anche le chiamate dirette a `/api/v1/agent/tools/{name}` generano un'approvazione invece di eseguire. Test in `tests/test_agent_approval_p8.py`. |

### ✅ Risolti: P10 testo del consenso (2026-12-05)

| ID | Correzione |
|---|---|
| P10 | Il testo del consenso salvato era diverso da quello mostrato nella casella di spunta (nel form playbook mostrava "marketing e il materiale richiesto", salvava solo "ricevere il playbook", con finalità registrata `marketing`). Ogni form invia **esattamente il testo mostrato**: le pagine non localizzate usano una sola costante per etichetta e payload, le pagine localizzate inviano la stringa tradotta effettivamente visualizzata. Lato server, `submit_playbook` rifiuta con 422 un consenso il cui testo non menziona il marketing, coerentemente con la finalità registrata. Test: `tests/test_forms_router.py` e `frontend/test/app/forms/forms.test.tsx` (il test verifica che il payload coincida con l'etichetta a schermo). |

**Da sapere su P10:**
- I consensi **già registrati** con il vecchio testo restano invariati (traccia storica) e non dimostrano un consenso al marketing: non usarli per campagne.
- Aggiunto `tests/conftest.py`: il rate limiter (5/min sui form) viene azzerato tra i test, che altrimenti si bloccavano a vicenda.

### ✅ Risolti: P18 form booking e assessment (2026-12-05)

| ID | Correzione |
|---|---|
| P18 | Aggiunti gli endpoint pubblici mancanti: `POST /api/v1/forms/assessment` (crea il lead, registra il consenso con finalità `service_communication`, notifica il team) e `POST /api/v1/forms/booking` (cerca lo slot libero nella data e fascia richiesta — mattina 09-12, pomeriggio 14-18 — e prenota via `create_booking` con claim atomico; se non c'è nessuno slot risponde 409). Le pagine dei form funzionano senza modifiche al payload. Test in `tests/test_forms_router.py` e `tests/test_booking_service.py`. |

### ✅ Fatto: F2 rimbalzi e reclami (2026-12-05)

| Funzione | Realizzazione |
|---|---|
| F2 | Webhook pubblico `POST /api/v1/webhooks/resend` con verifica firma Svix (`svix-id`/`svix-timestamp`/`svix-signature`, HMAC-SHA256 sul corpo esatto, finestra anti-replay 5 min). **Fail closed:** senza `RESEND_WEBHOOK_SECRET` il webhook resta chiuso. `email.bounced` con tipo `Permanent` → email marcata `invalid` sul lead, inserimento in suppression list (`reason=bounce`), iscrizioni alle sequenze messe in pausa; `Temporary` → solo pausa (`soft_bounced`). `email.complained` → opt-out immediato in suppression list (`reason=complaint`), iscrizioni `unsubscribed`, notifica a tutti gli admin. Il bounce rate (finestra 7 giorni su `email_events`, campione minimo 20 esiti) oltre il 3% sospende **tutti** gli invii marketing al choke point di `send_email_ex` e notifica l'admin; `POST /api/v1/bounces/resume` (admin) riattiva. Test in `tests/test_f2_bounces.py`. |

**Da sapere su F2:**
- Il threshold e il campione minimo sono configurabili: `BOUNCE_RATE_THRESHOLD` (default 3.0%) e `BOUNCE_RATE_MIN_SAMPLE` (default 20).
- Da configurare in produzione: webhook su `https://<backend>/api/v1/webhooks/resend` con gli eventi `email.delivered`, `email.bounced`, `email.complained`, e `RESEND_WEBHOOK_SECRET` dalla dashboard Resend.
- Resend richiede rimbalzi < 4% e reclami < 0,08%: la soglia del 3% interviene prima del limite contrattuale.

### ✅ Fatto: F4 controllo pre-invio (2026-12-05)

| Funzione | Realizzazione |
|---|---|
| F4 | Controllo deterministico (no AI) in `services/pre_send_check.py`, eseguito in `send_email_ex` per i soli invii marketing. Regole: tag di unione non sostituiti (`{{...}}`, `{firstName}`, `%NAME%`), frasi vietate (lista fissa configurabile nel modulo), lunghezza (oggetto > 150 o corpo > 6000 caratteri), più di 3 link distinti (il link di disiscrizione non conta), HTML con testo nascosto (`display:none`, `font-size:0`, commenti), destinatario in suppression list, senza scheda lead, o con email marcata `invalid`/`complained`, footer legale mancante (ragione sociale, sede, P.IVA se configurate, riga di opt-out). `marketing_footer` ora include il blocco legale richiesto. Test in `tests/test_pre_send_check.py` (15 casi, incluso il template welcome reale che deve passare). |

**Da sapere su F4:**
- Adattamenti rispetto alla checklist Harvey (documentati nella roadmap): "corpo in HTML" → solo contenuto nascosto (le email del prodotto sono HTML); limite link 3 invece di 1; "indirizzo non `verified`" rinviato a F3.
- Un'email bloccata da F4 fallisce l'invio: nelle sequenze il meccanismo di retry (P4) riprova 3 volte e poi mette in pausa l'iscrizione.

### ✅ Fatto: F14 outbox con approvazione (backend)

| Funzione | Realizzazione |
|---|---|
| F14 | Gli step delle sequenze con `requiresApproval` (default **true**) finiscono in `email_outbox` invece di essere inviati: revisione una email alla volta con contesto del lead (azienda, fonte, verifica, segnali). API `/api/v1/outbox` — `GET` (lista per stato), `PATCH /{id}` (modifica), `POST /{id}/approve` (invia dal choke point marketing: F1/F2/F4) e `POST /{id}/reject` (salta lo step, la sequenza continua). Ogni decisione va in audit log. Il passaggio all'invio automatico (`requiresApproval=false`) è riservato all'admin per singola sequenza. Code idempotente per iscrizione+step. Test in `tests/test_email_outbox.py`. |

**Da sapere su F14:**
- L'invio approvato registra l'invio in `email_sends` e avanza l'iscrizione come l'invio diretto; se `send_email_ex` fallisce (es. blocco F4 dopo una modifica) la email torna `pending`.
- UI in `frontend/app/[locale]/crm/outbox/`: revisione una-alla-volta con contesto del lead accanto (nome sequenza, step X/Y, link alla scheda lead), anteprima in iframe sandboxed, tasti rapidi A/E/R/J/K (disattivati durante la modifica del testo), pannello della decisione per le email già inviate/rifiutate (chi, quando, id email) e aggiornamento automatico della coda pending ogni 30s. Test in `frontend/test/components/OutboxPage.test.tsx`.
- Il toggle `requiresApproval` è gestito anche dalla pagina sequenze (`crm/emails`): checkbox nel create/edit (default attiva, disattivabile — il backend lascia farlo solo all'admin), badge «Con approvazione»/«Invio automatico» sulle card e badge con il conteggio delle email in attesa che linka all'outbox. Resta aperto un eventuale allineamento con le approvazioni dell'agente (P8) in un'unica vista.

### ✅ Fatto: F15 gestione risposte (backend)

| Funzione | Realizzazione |
|---|---|
| F15 | L'evento `email.received` del webhook Resend (già firmato Svix, F2) viene instradato a `services/reply_service.py`: il corpo viene recuperato dall'API Resend (il webhook porta solo i metadati), la risposta è classificata in modo **deterministico** (no AI) in `interested / objection / not_now / opt_out / out_of_office / bounce / other`, con flag `needsHuman` per richieste di prezzo/contratto/call. Il testo quotato e gli URL (es. link di disiscrizione nei footer) vengono ignorati prima del confronto. La risposta è registrata in `email_replies` (snippet di 500 caratteri, minimizzazione dati) e collegata al lead. Le iscrizioni alle sequenze del mittente si fermano subito (`unsubscribed`); per `out_of_office` e `bounce` solo `paused`, così restano ripristinabili. Le email in outbox `pending` per quel contatto vengono `cancelled`. Opt-out → suppression globale (`reason=unsubscribed`, `source=reply:opt_out`) + notifica admin. `needsHuman` → task CRM (`type=call`, priority high, assegnata al referente del lead) + notifica admin. Ogni risposta genera un'activity `email_reply` sul lead. API `GET /api/v1/email-replies` (filtri `classification`, `leadId`). GDPR: `email_replies` coperte da export Art. 20 e anonimizzazione Art. 17. Test in `tests/test_f15_replies.py`. |

**Da sapere su F15:**
- La classificazione è a frasi (IT + EN) con priorità: fuori ufficio → rimbalzo → opt-out → non ora → obiezione → interessato. Una auto-reply "fuori ufficio" che contiene "unsubscribe" nel footer viene classificata come fuori ufficio, non come opt-out.
- Un'iscrizione fermata da una risposta resta `unsubscribed` per quella sequenza (come per P3): la ripresa è solo umana (opt-out globale escluso, che vale per tutti i canali marketing).
- L'opt-out riconosciuto dal testo è conservativo: solo frasi esplicite ("non contattarmi", "unsubscribe"…), non generici "non sono interessato" (classificati come obiezione).
- In produzione va attivato su Resend il webhook `email.received` sullo stesso endpoint `https://<backend>/api/v1/webhooks/resend`; il corpo si recupera via API quindi serve una `RESEND_API_KEY` valida. Con la chiave finta/mock il corpo non viene recuperato e la classificazione usa il solo oggetto.
- UI in `frontend/app/[locale]/crm/email-replies/`: lista con filtri per classificazione, badge "da umano", dettaglio con estratto e link alla scheda lead. Manca un'unica inbox (email + WhatsApp).

### ✅ Risolto: P14 configurazione deploy (2026-12-05)

| ID | Correzione |
|---|---|
| P14 | Le pipeline di deploy passano ora al backend anche `APOLLO_API_KEY` e le chiavi LLM (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) via **Secret Manager** (`--set-secrets`, stesso pattern di Resend/Meta): aggiornati `cloudbuild.yaml` e `scripts/deploy.sh`. `scripts/setup-gcp.sh` crea i placeholder dei nuovi secret (con hint per valorizzarli) e concede l'accesso al service account del backend. Test di regressione in `tests/test_deploy_safety.py`. **Nota operativa:** prima del deploy serve rieseguire `setup-gcp.sh` (o creare i secret a mano), altrimenti `gcloud run deploy` fallisce per secret mancanti. |

### ✅ Risolto: P12 arricchimento (2026-12-05)

| ID | Correzione |
|---|---|
| P12 | Come dichiarato nella docstring, `enrich()` **non sovrascrive più i campi già compilati** del lead (top-level e `customFields`): i valori presenti (non vuoti) restano invariati e solo i campi mancanti vengono riempiti dal sito. Verifica con `_is_filled`. Inoltre `_is_robots_allowed` è **fail closed**: se `robots.txt` non è leggibile (errori di rete) lo scraping viene saltato; 404/410 resta "allow all" come da standard. Test in `tests/test_enrichment_service.py`. |

### ✅ Risolto: P11 job email-sequence (2026-12-05)

| ID | Correzione |
|---|---|
| P11 | `send_sequence_email` non era più un placeholder che crashava (`db` richiesto e mai passato): ora consegna davvero lo step di sequenza al lead passando da `email_sequence_service._deliver_step`, unico punto di invio — quindi valgono dedup, opt-out, suppression, outbox (F14) e retry (P4). Parametri: `lead_id`, `sequence` (id), `step` (indice, default 0). Ritorna False se la sequenza non esiste, il lead non è iscritto o lo step non è quello corrente. Il job `email-sequence` restituisce ora `delivered`. Test in `tests/test_send_sequence_email.py`. |

### ✅ Risolto: P17 recupero password (2026-12-05)

| ID | Correzione |
|---|---|
| P17 | Il link "Password dimenticata?" della pagina di login apre un dialog di recupero: inserita l'email (precompilata da quella del form), Firebase invia l'email di reset (`sendPasswordResetEmail`), con stato di conferma ed errori dedicati. Lo stesso flusso è disponibile dalle Impostazioni — Sicurezza. Test in `frontend/test/components/LoginPage.test.tsx`. |

### ✅ Risolto: P13 pianificazione sequenze e promemoria (2026-12-05)

| ID | Correzione |
|---|---|
| P13 | Scheduler **in-process** (`services/scheduler_service.py`) avviato all'avvio FastAPI e disattivabile con `SCHEDULER_ENABLED=false`. Tre job periodici: `email_sequences` (`process_due_enrollments`, default 15 min — l'invio resta entro le 24h della chiave di idempotenza Resend), `task_reminders` (default 60 min), `appointment_reminders` (default 15 min). Coordinamento tra più istanze via Mongo (`scheduler_locks`): il tick che sposta `nextRunAt` esegue il job, gli altri saltano. Ogni run registra `lastRunAt`/`lastStatus`/`lastResult`/`lastError`. Endpoint admin `GET /api/v1/admin/scheduler` e `POST /api/v1/admin/scheduler/{job}/run?force=` (solo admin). Intervalli configurabili via env: `SCHEDULER_TICK_SECONDS`, `SCHEDULER_SEQUENCES_INTERVAL`, `SCHEDULER_TASK_REMINDERS_INTERVAL`, `SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL` — vedi `.env.example`. Test in `tests/test_scheduler.py`. |

**Da sapere su P13:**
- Gli handler interni `/tasks/handlers/...` (Cloud Tasks/Scheduler) restano disponibili per trigger esterni, ma non servono più al funzionamento quotidiano: senza client Cloud Tasks `enqueue_task` resta un no-op e non tocca questi job.
- In produzione con più istanze Cloud Run il lock Mongo evita i doppi invii; con una sola istanza il comportamento è identico.
- Test end-to-end del flusso sequenze + promemoria in `tests/test_e2e_sequences_reminders.py`: MongoDB reale e servizi reali (sequenze, outbox, risposte, suppression, scheduler), simulato solo il trasporto email. Copre iscrizione → tutti gli step → completamento, approvazione outbox, stop alla risposta con opt-out, retry su invio fallito, promemoria task e appuntamenti via scheduler con anti-duplicato, tick completo con più job insieme.
- **`enqueue_task` senza Cloud Tasks non è più un no-op**: il job viene eseguito in-process (`app/tasks/jobs.py`, condiviso con gli handler HTTP) con la stessa semantica fire-and-forget della coda — score, welcome email, processamento form e arricchimento funzionano anche in locale e in Docker senza GCP. Con il client Cloud Tasks il comportamento è invariato. Test in `tests/test_cloud_tasks.py`.

### ✅ Fatto: F16 gestione appuntamenti e agenda (2026-12-05)

Funzione **fuori dalla roadmap lead generation** (F1–F15), richiesta come F16.

| Funzione | Realizzazione |
|---|---|
| F16 | Entità `appointments` (titolo, descrizione, lead/deal, intervallo `startTime`–`endTime`, tipo `call/video/in_person`, luogo, partecipanti, referente `assignedTo`, `reminderMinutesBefore`, note). Stati: `scheduled` → `completed` / `no_show` / `cancelled` (transizioni ammesse solo da `scheduled`, altrimenti 409). API `/api/v1/appointments` — `GET` (intervallo `start`/`end` + filtri `assignedTo`/`status`/`leadId`), `POST`, `GET/PATCH /{id}`, `POST /{id}/cancel|complete` (`{noShow}`), più `POST /reminders/send` e `GET /reminders`. Ogni azione sul lead genera un'activity. Promemoria email (categoria **servizio**) al referente quando mancano `reminderMinutesBefore` minuti, anti-duplicato in `appointment_reminders` (bucket `upcoming`); il trigger è lo scheduler in-process (P13) oppure manuale da `/api/v1/appointments/reminders/send`. Il calendario mensile (`/api/v1/calendar/events` e `/upcoming`) include gli appuntamenti con `type: "appointment"`. UI in `frontend/app/[locale]/crm/agenda/`: vista **settimana/giorno** con griglia oraria 08–20 (colonna di oggi evidenziata), creazione cliccando una fascia vuota, dialog di modifica con azioni concludi / no-show / annulla, selettore lead e utenti, invio promemoria manuale. Filtri per referente e stato; **drag&drop** di un appuntamento su un'altra fascia per ripianificarlo (durata invariata); pannello laterale con i prossimi 7 giorni; scorciatoie N nuovo, T oggi, D giorno, W settimana, frecce per il periodo. Test: `tests/test_appointments.py` (12), `frontend/test/hooks/useAppointments.test.tsx` (5), `frontend/test/components/AgendaPage.test.tsx` (4). |

**Da sapere su F16:**
- Il promemoria parte per ogni appuntamento `scheduled` il cui momento di preavviso è già trascorso e che inizia ancora in futuro; la ripianificazione (PATCH di `startTime`) non resetta l'anti-duplicato, quindi per un nuovo promemoria serve `force` o una riga nuova. Da valutare se serve il reset.
- I datetime escono da MongoDB come naive (UTC): il frontend li tratta come orari locali del browser, come il resto del CRM. Nessuna gestione multi-fuso.
- Collezioni: `appointments`, `appointment_reminders`. Indici in `init_db.py`.

### 🔴 Da risolvere prima di andare in produzione

*Nessuno al momento.* (P5, P6 e P7 risolti — vedi sezioni precedenti.)

### 🟡 Importanti

| ID | Problema | Dove |
|---|---|---|
| P15 | **Indirizzo del backend errato nel frontend su Cloud Run.** Next.js fissa i `rewrites` durante la build: l'indirizzo è stato trovato nel manifest dell'immagine Docker. Le pipeline passano `BACKEND_URL` solo all'avvio, quindi l'immagine userebbe `localhost:8088`. Anche i form usano `localhost:8000` se manca `NEXT_PUBLIC_API_URL`. Il Dockerfile ora accetta entrambi come argomenti di build: **vanno aggiunti alle pipeline**. Non verificato su Cloud Run. | `cloudbuild.yaml`, `cloudbuild-frontend.yaml`, `scripts/deploy.sh` |
| P16 | **Email degli utenti non univoca nel database.** `init_db.py` crea prima un indice normale `email_1`. La creazione di quello univoco fallisce per il nome già usato e genera solo un avviso. Riprodotto in Docker. Prima della correzione, cercare eventuali duplicati. | `init_db.py` |

## 4. Vincoli esterni verificati

Fonti controllate il 2026-12-01. Non sostituiscono un parere legale.

1. **Resend non si può usare per email a freddo.** La [Acceptable Use Policy](https://resend.com/legal/acceptable-use) (aggiornata il 13 ottobre 2026) vieta cold outreach, liste acquistate e contatti raccolti tramite scraping, e richiede un opt-in esplicito. Un dominio separato non cambia la regola. Per gli invii consentiti, i limiti sono rimbalzi sotto il **4%** e reclami sotto lo **0,08%**. L'account può essere chiuso.
2. **In Italia il legittimo interesse non sostituisce il consenso per le email promozionali.** Lo conferma il Garante nel [provvedimento del 23 ottobre 2025](https://www.garanteprivacy.it/home/docweb/-/docweb-display/docweb/10197577), sulla base dell'art. 130 del Codice. L'eccezione "soft spam" riguarda i già clienti e prodotti o servizi analoghi. Le [Linee guida del 2013](https://www.garanteprivacy.it/home/docweb/-/docweb-display/docweb/2542348) escludono l'uso senza consenso di indirizzi presi da siti, elenchi pubblici e INI-PEC. L'art. 130 tutela il "contraente", quindi il B2B non è automaticamente escluso.

**Conseguenza: gli invii a freddo restano bloccati.** Cambiare fornitore risolve solo il punto 1, non il punto 2. Anche chiedere il consenso via email va valutato da un legale. Trovare un'azienda non autorizza a scriverle; anche la raccolta di dati personali richiede una base giuridica e un'informativa.

## 5. Ordine di lavoro consigliato

Proposta, non ancora approvata:

1. ~~**Sequenze affidabili:** P1–P4~~ ✅ fatto. Prima di usare dati esistenti, controllare le vecchie iscrizioni (sezione 3).
2. ~~**F1:** lista "non contattare" controllata prima di ogni invio marketing, con conservazione minima dopo la cancellazione GDPR (P9)~~ ✅ fatto (manca il riconoscimento dell'opt-out nelle risposte, vedi F15).
3. **Sicurezza e conformità:** ~~P5, P6, P7, P8, P10, F2, F4, F14 e F15~~ ✅ fatti. Prima di campagne marketing: usare solo consensi con testo coerente (P10 risolto per i nuovi).
4. **Decisione legale e commerciale:** scegliere come acquisire contatti con un consenso valido (per esempio form, eventi o contenuti). Poi rivedere F3, F5, F6 e i KPI.
5. **F7–F10:** partire dalla ricerca di aziende, limitando i dati personali e senza collegarla agli invii.
6. **Prima di qualsiasi campagna consentita:** ~~F2, F4, outbox con approvazione (F14), blocco della sequenza alla risposta e riconoscimento degli opt-out (F15)~~ ✅ fatti (backend + UI).

## 6. Documenti da non usare come stato attuale

| Documento | Perché |
|---|---|
| `PRODUCTION_TASKS.md` | Parla di 109 test e di problemi già risolti |
| `docs/task.md` | Fermo a maggio 2026, basato in parte su Firestore |
| `tasks/todo.md` | Vecchia lista dell'agente marketing: le caselle non riflettono i moduli già consegnati |
| `docs/agent-crm-roadmap-tasks.md` | La gap analysis iniziale precede le fasi A–G |
| `docs/CRM_ARCHITECTURE_PHASE*.md` | Specifiche storiche. Esempio: lo scheduler descritto nella Fase 2 non è nel codice |
| `docs/crm-agent-documentazione.md` | Utile per l'agente, ma il totale di 371 test è superato. "Produzione-ready" va letto insieme agli altri problemi noti |

**Da chiarire:** `.firebaserc` usa `aichain-crm-dev` e `aichain-crm-prod`, mentre README e pipeline usano `level-facility-479122-u4`. Il README indica le fasi 3–20, ma la cronologia Git arriva alla Phase 26.
