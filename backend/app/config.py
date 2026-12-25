from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""            # default key (ops sync, web chat)
    mongodb_uri: str = ""            # empty => in-memory store (local dev and tests only)
    mongodb_db: str = "delivery_ndr"
    eval_hooks: bool = False         # EVAL_HOOKS=1 enables /api/eval/*
    ops_user: str = "ops"
    ops_password: str = "ops"        # CHANGE on the deployed server
    pii_salt: str = "dev-salt"       # CHANGE on the deployed server
    reminder_after_seconds: int = 900
    worker_interval_seconds: int = 30
    poll_minutes: float = 0          # pull new NDRs every N minutes; 0 = off
    poll_max_new: int = 50           # most new conversations per poll


settings = Settings()
