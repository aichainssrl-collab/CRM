# 🧠 AiChain CRM - LLM Wiki (Obsidian Vault)

Benvenuto nella Wiki di AiChain CRM. Questa directory è concepita come un **Vault di Obsidian** ed è la fonte principale di contesto e "memoria" per il progetto.

Sia gli sviluppatori umani che gli agenti AI (LLM) devono consultare questa wiki per comprendere il contesto, l'architettura e le decisioni prese finora, e devono **aggiornarla regolarmente** quando vengono introdotte nuove logiche, modificati i paradigmi o effettuate nuove scelte architetturali.

## 🗂 Struttura della Wiki

- [[01_Project_Context]] - Cos'è AiChain CRM, obiettivi e dominio.
- [[02_Architecture]] - Come è strutturato il sistema, interazioni tra i componenti.
- [[03_Tech_Stack]] - Tecnologie utilizzate nel frontend e nel backend.
- [[04_ADRs/00_ADR_Template|ADRs (Architecture Decision Records)]] - Registro delle decisioni architetturali importanti.
- [[04_ADRs/003_Docker_Compose_Locale|ADR-003: Docker Compose]] - Come avviare tutto il progetto in locale.
- [[04_ADRs/004_Login_Locale_Emulatore|ADR-004: Login locale]] - Come accedere senza credenziali Firebase (mai in produzione).
- [[04_ADRs/005_Suppression_List_GDPR_Erasure|ADR-005: Lista non contattare]] - Suppression list (F1) e conservazione minima dopo la cancellazione GDPR (P9).
- [[04_ADRs/006_Openapi_Company_Discovery|ADR-006: Ricerca aziende]] - Openapi Company API (F7), collezione `companies` separata dai lead.
- [[05_LLM_Guidelines]] - Regole specifiche per l'interazione degli agenti AI con questo progetto.
- [[06_Lead_Generation_Roadmap]] - Sintesi della ricerca sui tool di lead generation e roadmap delle funzioni da aggiungere.
- [[07_Stato_Progetto]] - **Da leggere per primo:** stato verificato, problemi aperti, vincoli e prossimi passi.
- [[../crm-agent-documentazione|CRM Agent (A–G)]] - Agent NLP su tutto il CRM: API, tool, HITL, metrics.

---
*Nota per gli LLM: Utilizza questa wiki per rispondere a domande sull'architettura. Se modifichi l'architettura, crea un nuovo ADR.*
