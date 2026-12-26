from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class EnvironmentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    DATABASE_URL: str
    SQL_ECHO: bool = False

    RABBITMQ_URL: str
    RABBITMQ_MANAGEMENT_PORT: int
    QUEUE_BACKEND: Literal["rabbitmq", "memory"] = "rabbitmq"

    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str
    SMTP_PASSWORD: str
    SMTP_FROM: str
    SMTP_START_TLS: bool = False

    WEBHOOK_TIMEOUT_SECONDS: float = 10.0

    MAX_RETRY_ATTEMPTS: int
    RETRY_BACKOFF_BASE: int
    RETRY_INITIAL_DELAY: int

    LOG_LEVEL: str = "INFO"


@lru_cache
def get_environment_variable():
    return EnvironmentSettings()
