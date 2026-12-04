# ADR-004: Login locale con l'emulatore Firebase Auth

## Status
Accepted. Estende l'ADR-003. Vale **solo per l'uso locale**: non cambia l'autenticazione in produzione.

## Date
2026-12-01

## Context
Senza le credenziali Firebase non si può entrare nel CRM locale. La password non si può recuperare da MongoDB, perché la gestisce Firebase.

## Decision
Il file separato `docker-compose.local-auth.yml` aggiunge l'emulatore Firebase Auth. Va sempre usato insieme a quello principale:

```bash
docker compose -f docker-compose.yml -f docker-compose.local-auth.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.local-auth.yml run --rm create-admin
docker compose -f docker-compose.yml -f docker-compose.local-auth.yml down   # conserva i dati (con -v li CANCELLA)
```

- **Account:** `create-admin` crea `admin@aichain.it` nell'emulatore o ne cambia la password. Usa l'UID già presente in MongoDB e chiede la password nel terminale. `admin` è il ruolo più alto: non esiste un ruolo "superuser".
- **Backend:** nessuna modifica al codice. `firebase-admin` usa l'emulatore quando trova `FIREBASE_AUTH_EMULATOR_HOST`.
- **Frontend:** usa l'emulatore solo se `NEXT_PUBLIC_LOCAL_AUTH_URL`, fissata durante la build, contiene un indirizzo `localhost` o `127.0.0.1`. Non si usa `NEXT_PUBLIC_USE_EMULATOR`, perché è già attiva in `backend/cloudbuild.yaml`. L'immagine ha un nome diverso: `aichain-crm-frontend:local-auth`.
- **Isolamento:** il progetto `demo-aichain-crm` e l'assenza di credenziali evitano collegamenti a un Firebase reale. La porta 9099 è raggiungibile solo da questo PC.
- **Dipendenze:** `firebase-tools` 15.35.0, con versioni e hash fissati nel lockfile e script di installazione disattivati. Java non serve per il solo emulatore Auth.

## Alternatives Considered
- **Firebase reale:** resta la scelta per la produzione e per usare gli account veri, ma richiede l'accesso alla console.
- **Disattivare l'autenticazione nel backend:** scartata, perché aggiungerebbe al codice un modo per saltare il login.

## Consequences
- ⚠️ **Mai in produzione:** con `FIREBASE_AUTH_EMULATOR_HOST` il backend accetta token non firmati. Questa variabile e `NEXT_PUBLIC_LOCAL_AUTH_URL` non devono mai comparire nelle pipeline.
- ⚠️ L'emulatore **salva le password in chiaro** nel volume `aichain-crm_firebase_auth_data`: usare una password dedicata.
- Gli account vengono salvati quando l'emulatore si ferma normalmente. Dopo un arresto improvviso, le ultime modifiche possono andare perse: basta eseguire di nuovo `create-admin`.
- Usando solo `docker-compose.yml` si torna alla configurazione dell'ADR-003: il login locale non funziona più finché non si usano di nuovo entrambi i file.
- L'immagine dell'emulatore occupa circa 600 MB.
