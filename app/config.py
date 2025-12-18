from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    webhook_secret: str = Field(..., alias="WEBHOOK_SECRET")
    database_url: str = Field(..., alias="DATABASE_URL")
    log_level: str = Field(..., alias="LOG_LEVEL")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def ensure_secret(self):
        if not self.webhook_secret or not self.webhook_secret.strip():
            raise ValueError("WEBHOOK_SECRET must be set")
        return self


@lru_cache
def get_settings() -> "Settings":
    return Settings()
