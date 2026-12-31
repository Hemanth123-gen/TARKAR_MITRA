"""Loads environment-based application settings (from .env or real env vars)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Takrar Mitra"
    environment: str = "development"  # development | staging | production
    database_url: str = "postgresql+asyncpg://takrar:takrar@localhost:5432/takrar"
    opa_url: str = "http://localhost:8181"
    opa_timeout_seconds: float = 0.2  # plan: fail-closed if OPA is slower than 200 ms
    demo_mode: bool = True  # allows the demo clock + demo seed; set False for a real rollout
    seeds_dir: str = "../database/seeds"  # official CSVs + CHECKSUMS.sha256 (read-only)

    # ---- secrets: ONLY from environment / .env (generate with: python -m app.security.signing_keys) ----
    token_signing_key: str = ""  # base64 Ed25519 private key (32 bytes): login tokens + audit checkpoints
    token_key_id: str = "k1"  # noqa: S105 - a key NAME, not a secret
    field_encryption_keys: str = ""  # comma-separated Fernet keys; first one encrypts, all decrypt (rotation)
    lookup_hash_key: str = ""  # HMAC key for searchable hashes (mobile number lookup)
    webhook_secret: str = ""  # HMAC-SHA256 secret for webhooks

    # ---- auth settings ----
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    citizen_token_minutes: int = 30
    citizen_session_days: int = 30  # citizen stays logged in: absolute, from the code
    otp_minutes: int = 5
    otp_max_attempts: int = 5
    login_max_failures: int = 5
    lockout_minutes: int = 15
    # Staff 2-step code (authenticator app). Off by the team's choice for the demo: a correct password signs in
    # (lockout, rate limits and the 7-day session limit still apply). Set STAFF_2FA_REQUIRED=true to turn it on.
    staff_2fa_required: bool = False
    tracking_link_days_after_close: int = 30

    # ---- spam limits (shared Wi-Fi / CSC centres share one IP, so the IP limit is generous;
    #      the per-mobile limit is the real spam guard). Raise on staging for load tests. ----
    submit_limit_per_ip: int = 60  # per 10 minutes
    submit_limit_per_mobile: int = 5  # per hour
    track_limit_per_ip: int = 60  # tracking-link lookups per 10 minutes (stops token guessing)

    # ---- AI models (inference gateway order: GPU worker -> primary URL -> CPU backup -> human review) ----
    # The laptop GPU worker connects OUT over mTLS (port 8443) + WORKER_TOKEN; empty token = worker link off.
    worker_token: str = ""
    # Direct Ollama URL used when no worker is connected (laptop development). Empty on the server.
    llm_primary_url: str = "http://host.docker.internal:11434"
    llm_primary_model: str = "qwen3:4b-instruct-2507-q4_K_M"  # non-thinking build; bake-off winner goes here
    llm_backup_url: str = "http://host.docker.internal:11434"  # server: http://ollama:11434 (CPU backup container)
    llm_backup_model: str = "qwen3:1.7b"
    embed_model: str = "bge-m3"
    llm_timeout_seconds: float = 25.0           # laptop GPU worker / primary Ollama (fast)
    # the server CPU backup (qwen3:1.7b) is slower: measured 30 Dec on the server with the intake prompt,
    # 28 s warm and 55 s when the model first loads, so it gets its own, longer limit
    llm_backup_timeout_seconds: float = 90.0
    # Extension 04: small vision model (multimodal, already used locally) that describes before / after photos.
    # Only the laptop GPU worker / primary Ollama run it; the CPU backup has no vision model -> "not available".
    vision_model: str = "gemma3:4b"
    vision_timeout_seconds: float = 90.0
    embed_timeout_seconds: float = 30.0  # first call loads bge-m3 into memory

    # ---- agent thresholds (plan values; tuned on the test set) ----
    rag_min_similarity: float = 0.60  # weaker matches are not evidence (they often match only a place name)
    rag_margin: float = 0.05  # count only matches close to the best one
    duplicate_strong: float = 0.82
    duplicate_unclear: float = 0.75
    duplicate_window_hours: int = 72
    recurrence_count: int = 3
    recurrence_days: int = 30

    # ---- Langfuse Cloud (tracing is OFF until both keys are set; only masked data is sent) ----
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    # self-hosted: the API talks to http://langfuse-web:3000 privately, people open https://langfuse.<site>
    langfuse_public_url: str = ""

    # ---- outside services ----
    public_base_url: str = "https://localhost"
    n8n_webhook_url: str = ""  # e.g. http://n8n:5678/webhook/takrar-events ; empty = webhook events wait
    # Citizen e-mails. Real: smtp.gmail.com / 587 / the Takrar Gmail address / its app password (in .env only).
    # No username = the local Mailpit test inbox (tests only).
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    mail_from: str = "no-reply@takrar-mitra.local"
    cors_origins: str = "https://localhost"


@lru_cache
def get_settings() -> Settings:
    return Settings()
