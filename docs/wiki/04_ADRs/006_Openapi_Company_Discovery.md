# ADR-006: Ricerca aziende con Openapi Company API (F7)

## Status
Proposed — codice pronto in modalità finta (senza chiave) e sandbox. Produzione bloccata finché non sono chiusi i punti aperti in fondo.

## Date
2026-12-06

## Context
F7 chiede una fonte di aziende italiane per ricerca e qualifica. Vincoli:
- Niente email a freddo (Resend AUP; in Italia il legittimo interesse non sostituisce il consenso). La ricerca **non** va collegata agli invii.
- `LeadBase.email` è obbligatorio e non si usano email finte: le aziende senza email non possono diventare lead.
- Minimizzazione dei dati personali; nessun dato fuori dall'UE.

Openapi (openapi.it) espone dati ufficiali del Registro Imprese: `GET /IT-search` filtra per ATECO, provincia, comune, raggio GPS, fatturato, dipendenti, forma giuridica e stato attività. Esiste un ambiente sandbox (`test.company.openapi.com`) e un conteggio senza costo per record (`dryRun=1`).

## Decision
1. **Entità separata `companies`** (non lead). Chiave unica: `vatCode`. Ogni esecuzione è registrata in `discovery_runs` (filtri, livello, conteggi, autore).
2. **Solo dati d'impresa.** Il mapping (`openapi_company_service.map_company`) tiene ragione sociale, P.IVA, ATECO, forma giuridica, sede, CCIAA/REA, dipendenti, fatturato. Scarta **PEC, soci, codice SDI e ogni contatto**. Per le ditte individuali il codice fiscale (personale) non viene salvato.
3. **Livelli di arricchimento ammessi:** solo `start` e `advanced`. `pec`, `shareholders` e simili sono rifiutati dall'API del CRM (422).
4. **Controllo costi:** conteggio gratuito per tutti i commerciali; scaricamento a pagamento **solo admin**, con tetto `OPENAPI_MAX_RECORDS_PER_RUN` (default 200).
5. **Ambienti:** senza `OPENAPI_COMPANY_TOKEN` il servizio usa 3 aziende finte; il default di `OPENAPI_COMPANY_BASE` è la sandbox. La produzione richiede di cambiare l'URL in modo esplicito.
6. Nessun endpoint crea lead o avvia sequenze. Il passaggio azienda → lead avverrà solo con un contatto ottenuto con base giuridica valida (form, consenso, rapporto esistente).

Endpoint (`/api/v1/companies`): `GET /discovery/status`, `POST /discovery/count`, `POST /discovery/openapi` (admin), `GET /discovery/runs`, `GET /`, `GET /{id}`.

## Alternatives Considered
- **OpenStreetMap (Overpass):** gratis, ma senza P.IVA, ATECO, dipendenti o fatturato; copertura degli studi professionali disomogenea. Resta utile come integrazione per sito web e posizione.
- **Scraping Google Maps:** viola i termini di servizio; resta solo come pilota di misura (roadmap F7).
- **Apollo:** dati sulle persone (email nominative), extra UE, copertura PMI italiane scarsa. Resta facoltativo.
- **Email facoltativa sul lead:** avrebbe toccato tutti i punti di invio e i controlli. Un'entità separata isola il rischio.

## Consequences
- ✅ Dati ufficiali e deduplicati per P.IVA, filtrabili per i nostri target (studi professionali, PMI).
- ✅ Nessun dato di contatto salvato: rischio GDPR e rischio invii a freddo ridotti alla radice.
- ✅ Costo prevedibile: conteggio prima, tetto per esecuzione, solo admin.
- ⚠️ Servizio a pagamento a consumo; serve un budget mensile.
- ⚠️ Manca ancora la UI e il collegamento azienda → lead (con contatto lecito).

### Punti aperti (prima della produzione)
1. **Regione dei dati e DPA:** verificare per iscritto dove Openapi tratta i dati (regola "nessun dato lascia l'UE") e firmare il DPA.
2. **Formato del `dryRun`:** non documentato; il parsing è difensivo, da verificare in sandbox.
3. **ATECO 2025:** dal 2025 è in vigore la nuova classificazione; verificare quale codice restituisce l'API e adeguare i filtri.
4. **Budget:** fissare un tetto mensile e chi lo approva.
