from pydantic_settings import BaseSettings
from typing import List, Optional

class Settings(BaseSettings):
    # MongoDB
    MONGODB_URI: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "crm-aichain-db"

    # Firebase / GCP
    FIREBASE_PROJECT_ID: str = "aichain-crm-dev"
    FIREBASE_STORAGE_BUCKET: str = "aichain-crm-dev.appspot.com"
    FIRESTORE_DATABASE_ID: str = "(default)"
    GOOGLE_APPLICATION_CREDENTIALS_JSON: Optional[str] = None

    # Cloud Tasks
    GCP_LOCATION: str = "europe-west1"
    CLOUD_TASKS_QUEUE: str = "crm-tasks"
    BACKEND_INTERNAL_URL: str = "http://localhost:8000"

    # Email
    RESEND_API_KEY: str = "re_fake_key"
    EMAIL_FROM: str = "noreply@aichainsolutions.net"
    # Firma dei webhook Resend (Svix). Vuoto = webhook chiuso (F2).
    RESEND_WEBHOOK_SECRET: str = ""
    # Soglia bounce rate (percentuale) oltre la quale sospendere gli invii marketing
    BOUNCE_RATE_THRESHOLD: float = 3.0
    # Campione minimo di esiti prima di applicare la soglia (evita falsi allarmi)
    BOUNCE_RATE_MIN_SAMPLE: int = 20

    # Company block for PDF proposals/invoices
    COMPANY_NAME: str = "AiChain Solutions"
    COMPANY_ADDRESS: str = "Catania, Italia"
    COMPANY_EMAIL: str = "info@aichainsolutions.net"
    COMPANY_VAT_ID: str = ""
    COMPANY_IBAN: str = ""

    # Documents (PDF snapshots)
    DEFAULT_TAX_RATE: float = 22.0

    # WhatsApp Cloud API (empty = mock mode)
    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = "aichain-wa-verify"
    WHATSAPP_API_VERSION: str = "v20.0"
    # App Secret Meta: firma X-Hub-Signature-256 dei webhook (P6). Vuoto = webhook chiuso.
    WHATSAPP_APP_SECRET: str = ""

    # Security
    ALLOWED_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:3001"]
    RATE_LIMIT_PER_MINUTE: int = 60
    # Firma dei link di disiscrizione (F1). In produzione impostare un valore casuale.
    UNSUBSCRIBE_SECRET: str = "dev-only-unsubscribe-secret"
    # Base URL pubblica usata nei link (email, disiscrizione)
    PUBLIC_BASE_URL: str = "http://localhost:3000"

    # Meta Ads
    META_ACCESS_TOKEN: Optional[str] = None
    META_AD_ACCOUNT_ID: Optional[str] = None  # formato: act_XXXXXXXXX
    META_API_VERSION: str = "v19.0"

    # Apollo.io (empty = mock mode)
    APOLLO_API_KEY: str = ""
    APOLLO_API_BASE: str = "https://api.apollo.io/api/v1"

    # LLM Marketing Agent (multi-provider)
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    LLM_PROVIDER: str = "openai"  # openai | anthropic | gemini | ollama | custom
    LLM_MODEL: str = "gpt-4o"  # gpt-4o | claude-sonnet-4-20250514 | gemini/gemini-2.0-flash | qwen3:4b | ecc.
    LLM_BASE_URL: Optional[str] = None  # per endpoint custom/OpenAI-compatible
    # Modello locale (Ollama) per task leggeri — risparmia token API
    LLM_LOCAL_PROVIDER: str = "ollama"
    LLM_LOCAL_MODEL: str = "qwen3:4b"  # modello per suggerimenti, task semplici
    LLM_LOCAL_BASE_URL: str = "http://localhost:11434"
    MARKETING_SKILLS_DIR: str = "/Users/fred/.claude/plugins/marketplaces/marketingskills/skills"

    # Feature
    # Default sicuro (P5): senza configurazione esplicita DEBUG resta disattivo,
    # così gli handler interni non accettano token Bearer qualunque.
    DEBUG: bool = False

    # Scheduler in-process (P13): sequenze e promemoria.
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_TICK_SECONDS: int = 60
    # Almeno ogni ora per le sequenze: la chiave di idempotenza Resend copre 24h.
    SCHEDULER_SEQUENCES_INTERVAL: int = 900
    SCHEDULER_TASK_REMINDERS_INTERVAL: int = 3600
    SCHEDULER_APPOINTMENT_REMINDERS_INTERVAL: int = 900
    SCHEDULER_WORKFLOWS_INTERVAL: int = 300  # CRM-18: workflow programmati ogni 5 min

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

settings = Settings()
