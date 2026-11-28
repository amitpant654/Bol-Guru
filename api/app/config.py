from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings. Defaults mirror compose.yaml; see README env table."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "production"] = "development"
    database_url: str = "postgresql+asyncpg://bologuru:bologuru@db:5432/bologuru"
    redis_url: str = "redis://redis:6379/0"
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_realtime_model: str = ""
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
    secret_key: SecretStr = SecretStr("dev-only-insecure-secret-key-change-me")
    content_serve_mode: Literal["allow_drafts", "approved_only"] = "allow_drafts"
    content_dir: str = "/content"
    seed_demo_data: bool = True
    demo_password: SecretStr = SecretStr("bologuru-demo")
    session_hours: int = 12
    student_session_hours: int = 2

    @property
    def openai_key(self) -> str:
        return self.openai_api_key.get_secret_value().strip()

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


settings = Settings()
