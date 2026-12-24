from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str
    admin_secret: str = Field(min_length=24)
    public_base_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"
    draw_max_attempts: int = 10_000
    signup_rate_limit_per_hour: int = 10
    clue_delay_seconds: int = 600
    clue_worker_interval_seconds: int = 5
    clue_worker_enabled: bool = True

    message_sender: Literal["console", "whatsapp_cloud"] = "console"
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_api_version: str = "v21.0"
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
