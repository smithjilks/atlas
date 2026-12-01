"""Service configuration, read from environment variables (twelve-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATLAS_AI_", env_file=".env", extra="ignore")

    service_name: str = "ai-service"
    environment: str = "local"


@lru_cache
def get_settings() -> Settings:
    return Settings()
