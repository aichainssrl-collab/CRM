"""Crea l'admin locale nell'emulatore, o ne cambia la password (ADR-004).

La password viene chiesta nel terminale: non compare a schermo né nei log.
L'UID è quello che l'utente ha già in MongoDB, perché il CRM cerca per `_id`.
"""
import getpass
import os
import sys

import firebase_admin
from firebase_admin import auth
from pymongo import MongoClient

EMAIL = "admin@aichain.it"
EMULATOR = "firebase-auth:9099"


def main() -> None:
    # Protezione: non deve mai toccare un progetto Firebase reale
    if os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") != EMULATOR:
        sys.exit("Errore: lo script funziona solo con l'emulatore locale.")

    db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB_NAME"]]
    user = db["users"].find_one({"email": EMAIL})
    if not user:
        sys.exit(f"Errore: {EMAIL} non è nel CRM. Eseguire prima il seed.")
    if user.get("role") != "admin" or not user.get("isActive"):
        sys.exit(f"Errore: {EMAIL} non è un admin attivo nel CRM.")

    if not sys.stdin.isatty():
        sys.exit("Errore: eseguire il comando in un terminale interattivo.")
    print("Scegli una password usata SOLO qui: l'emulatore la salva in chiaro.")
    password = getpass.getpass("Nuova password (almeno 8 caratteri): ")
    if len(password) < 8:
        sys.exit("Errore: password troppo corta.")
    if password != getpass.getpass("Ripeti la password: "):
        sys.exit("Errore: le password non coincidono.")

    firebase_admin.initialize_app(options={"projectId": "demo-aichain-crm"})
    try:
        auth.update_user(user["_id"], email=EMAIL, password=password)
        print(f"Password aggiornata per {EMAIL}.")
    except auth.UserNotFoundError:
        auth.create_user(uid=user["_id"], email=EMAIL, password=password, email_verified=True)
        print(f"Account locale creato per {EMAIL}.")


if __name__ == "__main__":
    main()
