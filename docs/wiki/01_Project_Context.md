# 01 Project Context

## Cos'è AiChain CRM
AiChain CRM è un sistema di Customer Relationship Management progettato per l'azienda AiChain. Il sistema ha l'obiettivo di gestire l'intero ciclo di vita del cliente, dall'acquisizione dei lead (anche tramite form o CSV) fino alla gestione di deal, task, e meeting.

> Stato aggiornato, problemi aperti e prossimi passi: [[07_Stato_Progetto]].

## Moduli Principali
- **Lead Management**: Creazione, importazione (CSV/Excel), arricchimento, punteggio, segmenti e tracciamento delle attività sui lead.
- **Form & GDPR**: Gestione dei form di contatto pubblici, raccolta dei consensi (GDPR) e tracciamento.
- **Booking**: Prenotazione di slot per appuntamenti integrata nel sistema.
- **Task & Activity**: Gestione dei task assegnati agli utenti (sales) e tracciamento delle attività fatte sui lead.
- **Commerciale**: Pipeline, prodotti, proposte, fatture, workflow, sequenze e template email.
- **Marketing**: Contenuti, agente marketing, Meta Ads, Apollo (facoltativo) e monitoraggio competitor.
- **Comunicazioni e analisi**: Inbox WhatsApp, notifiche, analytics, report ed export. Non esiste un'inbox email.
- **Agente CRM (A–G)**: Chat con tool sui dati CRM, memoria, obiettivi, skill e approvazioni.

## Utenti e Ruoli
- **Admin**: Accesso completo al sistema, inclusi gestione degli utenti e cancellazione GDPR.
- **Sales**: Gestione quotidiana di lead, task e meeting. Può anche eliminare i lead (soft delete).

## Sicurezza e Autenticazione
Il sistema utilizza Firebase Authentication per gestire l'identità degli utenti, validando i token JWT lato backend tramite le dependency di FastAPI in `app/deps.py`.
