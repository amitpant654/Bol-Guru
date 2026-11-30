from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DEMO_PASSWORD = "bologuru-demo"  # noqa: S105  # public demo password, README (AUTH-07)


class Settings(BaseSettings):
    """Environment-driven settings. Defaults mirror compose.yaml; see README env table."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "production"] = "development"
    database_url: str = "postgresql+asyncpg://bologuru:bologuru@db:5432/bologuru"
    redis_url: str = "redis://redis:6379/0"
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_realtime_model: str = "gpt-realtime-2.1"
    openai_realtime_voice: str = "marin"
    openai_transcribe_model: str = "gpt-transcribe"
    openai_grader_model: str = "gpt-6-luna"
    openai_embedding_model: str = "text-embedding-3-small"
    voice_max_session_minutes: int = 20
    voice_silence_prompt_seconds: int = 15  # REL-03 (ADR-0009)
    voice_silence_pause_seconds: int = 45
    voice_sideband_recovery_seconds: int = 20  # REL-06
    pricing_file: str = "/config/pricing.yaml"
    log_level: str = "info"
    app_timezone: str = "Asia/Kolkata"
    secret_key: SecretStr = SecretStr("dev-only-insecure-secret-key-change-me")  # = DEV_SECRET
    content_serve_mode: Literal["allow_drafts", "approved_only"] = "allow_drafts"
    content_dir: str = "/content"
    seed_demo_data: bool = True
    public_demo_access: bool = False
    demo_password: SecretStr = SecretStr(DEFAULT_DEMO_PASSWORD)
    session_hours: int = 12
    student_session_hours: int = 2
    transcript_retention_days: int = 30  # SAFE-02 (app/retention.py)
    store_raw_audio: bool = False  # SAFE-02: raw audio is never stored; true is refused

    @property
    def openai_key(self) -> str:
        return self.openai_api_key.get_secret_value().strip()

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


DEV_SECRET = "dev-only-insecure-secret-key-change-me"  # noqa: S105  # the known default we refuse
MIN_SECRET_CHARS = 32


def unsafe_config(cfg: Settings) -> list[str]:
    """DEP-04: reasons this configuration must not start. Checked by the API, the worker and
    the migrate/seed job before they do anything (app.config.refuse_unsafe)."""
    problems = []
    if cfg.store_raw_audio:
        problems.append("STORE_RAW_AUDIO=true is not supported: raw audio is never stored")
    if cfg.transcript_retention_days < 1:
        problems.append("TRANSCRIPT_RETENTION_DAYS must be at least 1")
    if cfg.is_production:
        secret = cfg.secret_key.get_secret_value()
        if secret == DEV_SECRET or len(secret) < MIN_SECRET_CHARS:
            problems.append(
                f"SECRET_KEY must be set to a random value of {MIN_SECRET_CHARS}+ chars"
            )
        if cfg.content_serve_mode == "allow_drafts":
            problems.append("CONTENT_SERVE_MODE=allow_drafts is refused when APP_ENV=production")
        if cfg.seed_demo_data and not cfg.public_demo_access:
            problems.append("SEED_DEMO_DATA=true requires PUBLIC_DEMO_ACCESS=true in production")
    if cfg.public_demo_access and not cfg.seed_demo_data:
        problems.append("PUBLIC_DEMO_ACCESS=true requires SEED_DEMO_DATA=true")
    return problems


def refuse_unsafe(cfg: Settings) -> None:
    if problems := unsafe_config(cfg):
        raise SystemExit("Refusing to start (DEP-04): " + "; ".join(problems))


settings = Settings()
