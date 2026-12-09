# 06 Lead Generation — Sintesi ricerca e roadmap funzioni

> Stato: **Proposta** · Data: 2026-12-01 · Owner: CTO
> Origine: valutazione di progetti open source per la ricerca lead (ottobre–dicembre 2026).
> Obiettivo: portare nel CRM le strategie migliori trovate, **senza dipendere da Apollo o altri servizi a pagamento**, per il mercato Italia/UE.

> ⛔ **Aggiornamento del 2026-12-01: invii a freddo bloccati.**
> - **Resend** vieta cold outreach e contatti raccolti tramite scraping.
> - **In Italia** il legittimo interesse non sostituisce il consenso per le email promozionali. L'eccezione "soft spam" riguarda i già clienti.
>
> F3, F5, F6, i KPI e il pilota vanno rivisti **dopo un parere legale**. Le parti sugli invii a freddo restano come proposta storica e **non autorizzano a implementarli o attivarli**. Completare la Fase 1 non basta a sbloccarli. Fonti, problemi del codice e ordine di lavoro: [[07_Stato_Progetto]].

---

## 1. Decisioni prese

| Tema | Decisione |
|---|---|
| Target | Studi professionali (commercialisti, consulenti del lavoro, legali), PMI italiane, Enterprise/UE |
| Apollo | **Resta, ma facoltativo.** La pipeline gratuita è quella principale; Apollo si attiva solo se la chiave è configurata |
| Fonte aziende | **OpenStreetMap + siti aziendali** come base. Scraper di Google Maps **solo in pilota**, a basso volume, isolato |
| Invio | Nessuna email parte senza approvazione umana finché i KPI del pilota non sono verdi. **Invii a freddo bloccati** (vedi sopra) |
| LinkedIn | **Nessuna automazione** (viola i termini di LinkedIn). Solo bozze da copiare a mano. ✅ Rispettata dal 2026-12-05: lo scraping LinkedIn è stato rimosso dall'arricchimento (P7 in [[07_Stato_Progetto]]) |

---

## 2. Cosa abbiamo valutato

| Progetto | Cosa fa | Verdetto | Cosa prendiamo |
|---|---|---|---|
| [ethanplusai/harvey](https://github.com/ethanplusai/harvey) (MIT) | Agente vendite: trova aziende, legge i siti, scrive e invia email, gestisce risposte | Solido ma pensato per gli USA | **Molte idee**: segnali, verifica email, controllo pre-invio, warmup, opt-out, outbox con approvazione |
| [gosom/google-maps-scraper](https://github.com/gosom/google-maps-scraper) (MIT) | Estrae aziende da Google Maps + email dai siti | Migliore copertura Italia, ma viola i termini di Google | Solo pilota isolato |
| [reacherhq/check-if-email-exists](https://github.com/reacherhq/check-if-email-exists) (AGPL) | Verifica email senza inviare | Utile | Verifica email self-hosted |
| ultraprospect | OpenStreetMap + registro imprese francese | Solo Francia | Il modello: unire mappa + registro in una scheda azienda |
| [eracle/OpenOutreach](https://github.com/eracle/OpenOutreach) (GPLv3) | Lead finder con AI | Dipende da BetterContact (a pagamento) | Idea: ogni lead ha **il motivo scritto** per cui è adatto |
| [AgentSDR](https://github.com/Kandid-ai/AgentSDR) (MIT) | SDR multicanale | Dipende da 15 fornitori a pagamento | Niente |
| linkedin-agent-skill ([Jakeschincariol](https://github.com/Jakeschincariol/linkedin-agent-skill), ripubblicato da [avi691](https://github.com/avi691/linkedin-agent-skill)) (MIT) | 11 skill Claude per contenuti LinkedIn + umanizzatore | Sicuro; umanizzatore solo inglese | Formule di apertura, triage commenti/inbox, umanizzatore da tradurre in italiano |
| [avi691/arena-skill](https://github.com/avi691/arena-skill) (MIT) | 100 copie di Claude in torneo su un compito | Sicuro ma costoso (595 chiamate) | Fuori dal CRM. Uso occasionale con `--quick` per testi chiave |

**Registro imprese italiano:** non esiste un'API ufficiale gratuita. registroimprese.it e INI-PEC sono consultabili gratis una ricerca alla volta, non in massa. Partita IVA e PEC si ricavano quindi dal sito dell'azienda (la P.IVA deve comparire sul sito per legge).

---

## 3. Cosa c'è già nel CRM e cosa manca

Ricontrollato sul codice al commit `ef89687` (2026-12-01). "C'è" indica che il codice esiste, non che funzioni senza problemi. I codici P rimandano a [[07_Stato_Progetto]], che contiene anche lo stato di F1–F15.

| Funzione | Stato | Dove |
|---|---|---|
| Arricchimento dal sito (robots.txt, rate limit, tech stack) e da LinkedIn | ⚠️ da correggere (P7, P12) | `services/enrichment_service.py` |
| Punteggio lead | ✅ c'è | `services/scoring_service.py` |
| Segmentazione / filtri salvati | ✅ c'è | `segmentation_service.py`, `saved_filter_service.py` |
| Sequenze email + disiscrizione definitiva per sequenza | ✅ corrette (P1–P4) | `email_sequence_service.py` |
| Invio email (Resend EU) | ✅ c'è, **solo con opt-in** | `email_service.py` |
| GDPR: export, cancellazione, consensi append-only | ✅ P9 e P10 risolti (2026-12-05) | `gdpr_service.py` |
| Approvazioni umane (HITL) dell'agent | ⚠️ aggirabili (P8), non collegate alle sequenze | `agent_governance.py` |
| Skill modificabili dell'agent | ✅ c'è | `agent_skills_service.py` |
| Apollo | ✅ c'è (a pagamento) | `apollo_service.py` |
| **Fonte gratuita per trovare aziende** | ❌ manca | — |
| **Catalogo segnali con prove e affidabilità** | ❌ manca | — |
| **Verifica email** | ❌ manca | — |
| **Lista globale "non contattare"** (opt-out valido su tutte le sequenze) | 🟡 parziale (2026-12-05) | `suppression_list` con controllo comune negli invii marketing; mancano risposta a opt-out testuale e UI |
| **Gestione rimbalzi + blocco automatico** | ✅ fatto (2026-12-05) | webhook Resend firmato (Svix), suppression su rimbalzo permanente e reclamo, sospensione marketing oltre soglia |
| **Warmup del dominio e tetto giornaliero** | ❌ manca | — |
| **Controllo automatico prima dell'invio** | ✅ fatto (2026-12-05) | `pre_send_check.py` al choke point marketing; vedi F4 per le regole e gli adattamenti |
| **Base giuridica registrata per ogni lead** | 🟡 parziale | consensi dei form e nota negli import Apollo; il legittimo interesse non autorizza le email promozionali |
| **Gestione risposte email** (intento, stop sequenza alla risposta) | ❌ manca | solo i messaggi WhatsApp in arrivo |

---

## 4. Funzioni da aggiungere

Ordinate per priorità. **La Fase 1 è necessaria, ma non sblocca gli invii a freddo.** Prima di qualsiasi campagna consentita servono anche un'outbox minima (F14), il riconoscimento degli opt-out e lo stop alla risposta (F15).

### Fase 1 — Sicurezza di invio e compliance (prima di tutto)

**F1. Lista globale "non contattare"** *(da Harvey)*
> **Stato 2026-12-05: parziale.** Fatto: collezione `suppression_list` (hash dell'email, motivo, fonte), controllo comune prima di ogni invio marketing, link di disiscrizione firmato e pagina pubblica, API CRM di gestione. Mancano: riconoscimento dell'opt-out nelle risposte testuali, audit della rimozione, UI di amministrazione.

- Nuova collezione `suppressions`: email o dominio, motivo, fonte, data. Solo aggiunte, mai modifiche silenziose.
- Un opt-out vale **per sempre e per tutte le sequenze**. Una risposta successiva della stessa persona si legge ma non riceve risposta automatica.
- Riconoscere l'opt-out nelle risposte: "STOP", "no grazie", "cancellami", "non mi interessa", "rimuovimi", unsubscribe.
- Annullare un opt-out solo a mano, con motivo registrato nel log di audit.

**F2. Rimbalzi e blocco automatico** *(da Harvey)*
> **Stato 2026-12-05: fatto.** Webhook `POST /api/v1/webhooks/resend` con verifica firma Svix (fail closed). `email.bounced` permanente → email marcata `invalid`, suppression list, iscrizioni in pausa; temporaneo → solo pausa. `email.complained` → opt-out immediato + notifica admin. Bounce rate su finestra 7 giorni: oltre il **3%** (campione minimo 20 esiti) vengono sospesi tutti gli invii marketing e l'admin riceve notifica; `POST /api/v1/bounces/resume` (admin) riattiva.

- Webhook Resend (`bounced`, `complained`) → email marcata `invalid`, invii in coda per quel lead annullati.
- Se i rimbalzi superano il **3%** → stop di tutti gli invii a freddo e notifica all'admin.
- Un reclamo (spam) → opt-out immediato + notifica.

**F3. Verifica email** *(Reacher, self-hosted)*
- Stato per ogni indirizzo: `verified` / `risky` (catch-all) / `guess` / `invalid`. **Si invia solo a `verified`.**
- Imparare il **pattern** dell'azienda (`nome.cognome@`) e verificare un solo candidato, non tentare tutte le varianti.
- ⚠️ Reacher ha bisogno della **porta 25 in uscita**, che Cloud Run e GCP bloccano. Serve una piccola VM dedicata con porta 25 aperta, oppure un proxy SOCKS. È un servizio separato chiamato via HTTP e non modificato: licenza AGPL da far verificare all'ufficio legale.

**F4. Controllo prima dell'invio** *(da Harvey, senza AI, deterministico)*
> **Stato 2026-12-05: fatto.** `POST`/invio marketing passa da `pre_send_check.check_email` nel choke point `send_email_ex` (solo `category=marketing`; le email di servizio non vengono toccate). Regole implementate: tag di unione non sostituiti (`{{...}}`, `{...}`, `%...%`), frasi vietate (lista fissa), lunghezza (oggetto 150 / corpo 6000), troppi link (3, escluso il footer), HTML con testo nascosto, destinatario in suppression list o senza scheda lead o con email `invalid`/`complained`, footer legale mancante (ragione sociale, sede, P.IVA se configurata, riga di opt-out). **Adattamenti rispetto a Harvey:** "corpo in HTML" diventa "HTML con contenuto nascosto" (qui le email sono HTML per design); il limite di link è 3 invece di 1 (le email di prodotto hanno più CTA); "indirizzo non `verified`" è rinviato a F3. Il footer marketing (`marketing_footer`) ora include il blocco legale. Test in `tests/test_pre_send_check.py`.

Blocca l'email se trova uno di questi casi:
- tag di unione non sostituiti (`{{nome}}`);
- frasi vietate;
- lunghezza oltre il limite;
- più di un link;
- corpo in HTML;
- indirizzo non `verified`;
- destinatario presente in `suppressions`;
- mancata corrispondenza tra destinatario e scheda lead;
- footer mancante (ragione sociale, P.IVA, sede, riga di opt-out).

**F5. Warmup e tetti giornalieri** *(da Harvey)*
- **Dominio di invio dedicato** (mai `aichainsolutions.net`) con SPF, DKIM e DMARC. Pagina "Deliverability" con un controllo READY / NOT READY.
- Rampa: nessun invio a freddo per `min_days`, poi tetto che sale di `daily_increase` al giorno (es. da 10 a 50 al giorno per casella). Le risposte partono sempre.
- Pulsante per mettere in pausa tutti gli invii.

**F6. Base giuridica per ogni lead** *(GDPR)*

> ⛔ Da riscrivere dopo il parere legale. La regola "Italia → B2B con legittimo interesse documentato" **non va implementata** per le email promozionali.

- Campi nuovi sul lead: `dataSource` (es. `osm`, `website`, `maps_pilot`, `apollo`, `form`), `legalBasis` (`legitimate_interest` / `consent`), `legalBasisNote` (perché questa persona dovrebbe essere interessata), `collectedAt`.
- Si riusa il registro consensi append-only esistente.
- Informativa art. 14 GDPR inclusa nella prima email: chi siamo, dove abbiamo preso il dato, come opporsi.
- Regole per paese: Germania → serve il consenso; Italia → B2B con legittimo interesse documentato. Mai marketing su PEC.
- In seguito, opzionale: controllo per destinatario con Precleared.

### Fase 2 — Trovare e qualificare aziende (gratis)

**F7. Fonte aziende gratuita**
- **OpenStreetMap** (Overpass API, gratis): ricerca per comune o raggio + categoria (es. `office=accountant`, `office=lawyer`, `office=company`). Ogni città viene geocodificata una sola volta.
- **Pilota Google Maps** (`gosom/google-maps-scraper` in Docker, isolato): solo per misurare quanto copre in più rispetto a OSM. Volumi bassi, dati marcati `dataSource=maps_pilot`.
- Le aziende nuove entrano come lead con `status="discovered"` e non partono in nessuna sequenza finché non sono qualificate.
- Deduplicazione su dominio + P.IVA.

**F8. Arricchimento esteso** *(estende `enrichment_service.py`)*
- Dal footer o dalla pagina contatti: **P.IVA, PEC, ragione sociale, sede**.
- Dalla pagina team/chi siamo: nomi e ruoli dei decisori (titolare, partner, CFO, HR).
- Se non c'è un nome: solo indirizzi generici pubblicati dall'azienda (`info@`, `segreteria@`, `studio@`), mai indovinati. In quel caso l'email saluta lo studio, non una persona.
- Restano invariati robots.txt e il rate limit già presenti.

**F9. Segnali con prova e affidabilità** *(da Harvey: "ogni fatto è una riga")*
- Nuova collezione `observations`: `leadId`, `signalCode`, `value`, `confidence`, `evidenceUrl`, `observedAt`, `collector`.
- Le osservazioni non sovrascrivono: si accumulano e formano uno storico (es. "hanno cambiato software gestionale").
- Catalogo `signal_codes` governato. Ogni segnale si attiva solo dopo conferma esplicita dell'admin. Primi segnali utili per i nostri target:

| Segnale | Perché conta per noi |
|---|---|
| `USES_COMPETITOR` | Software gestionale o firma elettronica concorrente citati sul sito |
| `NO_E_SIGNATURE` | Moduli da scaricare e firmare a mano → target SignSisure |
| `HIRING_ROLE` | Assumono amministrativi, paghe o legali → carico di lavoro su contratti/documenti |
| `TEAM_SIZE` | Numero di professionisti dalla pagina team |
| `TECH_STACK` | Già presente in `enrichment_service` |
| `CONTACT_FOUND` / `EMAIL_STATUS` | Possiamo raggiungerli davvero? |

- Ogni segnale mostra cosa significa, quanto costa (zero per quelli gratuiti) e quante aziende lo hanno.

**F10. Liste target come query** *(da Harvey, si integra con `segmentation_service`)*
- Costruttore di liste: "deve avere X" + "esclude Y", con conteggio in tempo reale.
- Ogni lead in lista mostra il **motivo scritto** per cui è adatto *(da OpenOutreach)*.

### Fase 3 — Scrittura e canali

**F11. Skill di vendita in italiano** *(da Harvey, nello `agent_skills_service` esistente)*

Skill in markdown modificabili senza deploy:
- `email_frameworks_it`: regole di scrittura e frasi vietate;
- `signal_playbook_it`: come trasformare un segnale nella prima riga dell'email;
- `objection_handling_it`;
- `lead_qualification_it`.

Regole fisse:
- sequenza di 3 email (sotto 75, 75 e 40 parole);
- niente offerta nella prima email;
- nessun dato inventato: se manca un numero, compare `{{tuo numero}}` e la bozza viene segnalata.

**F12. Umanizzatore italiano** *(da linkedin-agent-skill)*
- Porting di `humanize.py` e `detect.py` (Python puro, senza dipendenze) dentro il controllo F4.
- `slop_it.json` con circa 100 frasi fatte italiane ("nel panorama odierno", "game changer", "soluzione innovativa e scalabile", "non è solo X, è Y", "siamo entusiasti di annunciare").
- Motivo: l'originale in italiano dà un punteggio falsamente buono (testato).

**F13. LinkedIn senza automazione** *(da linkedin-agent-skill, nel modulo Marketing)*

Funzioni:
- bozze di post (21 formule di apertura);
- commenti e risposte ai commenti con smistamento: lead / contenuto / pari / supporto / rumore;
- smistamento dei messaggi in arrivo;
- bozze di inviti (200 caratteri) e 2 follow-up.

Regole: tutto si copia a mano; massimo 20 inviti al giorno, indicato nella UI. I lead nati dai commenti o dai messaggi entrano nel CRM con `dataSource=linkedin_inbound`.

**F14. Outbox con approvazione** *(da Harvey, riusa `agent_governance`)*
- Un'email alla volta, con accanto il contesto: azienda, come è stato trovato l'indirizzo, stato della verifica, segnali usati.
- Tasti rapidi: A approva, E modifica, R rifiuta, J/K naviga. Niente "approva tutto" di default.
- Il passaggio all'invio automatico è una scelta esplicita dell'admin, per segmento.

**F15. Gestione risposte** *(verificato: per le email non esiste nulla)*
- Classificazione: interessato / obiezione / non ora / opt-out / fuori ufficio / rimbalzo.
- Stop della sequenza appena arriva una risposta.
- Se il prospect chiede un contratto o un prezzo, la conversazione passa a un umano.

> **Fuori da questa roadmap:** la **F16 — gestione appuntamenti e agenda** (richiesta in seguito) non riguarda la lead generation: implementata, vedi [[07_Stato_Progetto]].

---

## 5. Contratti API proposti (per sviluppo parallelo backend/frontend)

```
POST /api/v1/discovery/runs            {source: "osm"|"maps_pilot", area, categories[], limit}  → {runId, estimate}
GET  /api/v1/discovery/runs/{id}       → stato, aziende trovate, duplicati scartati
GET  /api/v1/signals/catalog           → codici, descrizione, costo, stato (proposed|confirmed|rejected), copertura
POST /api/v1/signals/{code}/confirm    (solo admin)
GET  /api/v1/leads/{id}/observations   → storico segnali con prova e affidabilità
POST /api/v1/leads/{id}/verify-email   → {status: verified|risky|guess|invalid}
GET  /api/v1/suppressions              /  POST (aggiunta)  /  POST /{id}/undo (con motivo, audit)
POST /api/v1/webhooks/resend           (firma verificata) bounce / complaint
GET  /api/v1/deliverability/check      → SPF, DKIM, DMARC, età dominio, rampa, bounce rate → READY|NOT_READY
GET  /api/v1/outbox                    /  POST /{id}/approve | /reject | PATCH /{id}
```

Tutti gli endpoint passano da `require_sales` (o `require_admin` dove indicato). Ogni azione di approvazione, opt-out e annullamento finisce nel log di audit.

---

## 6. KPI del pilota (2–4 settimane)

| KPI | Soglia per andare avanti |
|---|---|
| Lead trovati che risultano adatti dopo revisione umana | **≥ 20%** |
| Email `verified` sul totale dei lead | ≥ 40% |
| Tasso di rimbalzo | **< 3%** |
| Tasso di opt-out | < 2% |
| Tasso di risposta | ≥ 3% |
| Copertura aggiuntiva Google Maps rispetto a OSM | Se < 30% in più, si abbandona il pilota Maps |

---

## 7. Rischi

- **Termini di Google:** lo scraping di Maps li viola. Va tenuto solo come pilota isolato, eliminabile in un giorno.
- **Porta 25:** la verifica email non funziona su Cloud Run. Serve infrastruttura dedicata (vedi F3).
- **Reputazione del dominio:** mai inviare dal dominio principale. Senza warmup si finisce in spam in modo permanente.
- **GDPR:** senza F1 e F6 non si invia nulla. Il legittimo interesse va scritto per ogni segmento, non dato per scontato.
- **Quota AI:** la scrittura con LLM consuma budget. Si usa `litellm` già presente, con limiti giornalieri.

---

## 8. Domande aperte

1. **Dominio di invio:** quale nome? (es. `aichain-mail.it`) Chi gestisce i DNS?
2. **Verifica email:** VM dedicata con porta 25 (circa 5–10 €/mese, stima) o rinunciamo alla verifica SMTP e usiamo solo il controllo MX + pattern?
3. ~~**Approvazioni:** chi approva l'outbox? Solo admin o anche i commerciali?~~ **Risposta (2026-12-05):** i commerciali (`require_sales`) approvano, modificano e rifiutano le singole email; solo l'admin può disattivare l'approvazione obbligatoria per una sequenza.
4. **Volumi:** quanti invii a freddo al giorno a regime? (consigliato: max 50 per casella, più caselle)
5. ~~**Gestione risposte:** cosa fa oggi il CRM quando un lead risponde a una sequenza?~~ **Risposta (2026-12-01):** nulla. Le risposte email non vengono lette e la sequenza non si ferma.
6. **Segmenti prioritari:** da quale target partiamo nel pilota? Consiglio: commercialisti in 1–2 province, il segmento più omogeneo e con siti più completi. Per ora vale solo per ricerca e qualifica, non per gli invii.
7. **Acquisizione con consenso:** quali canali usiamo per ottenere contatti con un consenso valido? Chi segue il parere legale?
8. **Aziende senza email:** creiamo un'entità separata o rendiamo facoltativa l'email del lead? Oggi è obbligatoria. Da decidere prima di F7.
