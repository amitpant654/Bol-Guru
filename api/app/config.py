from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings. Defaults mirror compose.yaml; see README env table."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql+asyncpg://bologuru:bologuru@db:5432/bologuru"
    redis_url: str = "redis://redis:6379/0"
    openai_api_key: SecretStr = SecretStr("")
    openai_realtime_model: str = ""
    log_level: str = "info"


settings = Settings()
