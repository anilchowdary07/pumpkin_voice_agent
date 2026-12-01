from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    jwt_secret_key: str = "dev-insecure-secret-change-in-production"
    jwt_expire_minutes: int = 720
    public_base_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    database_url: str = "sqlite:///./vaanidesk.db"

    gemini_api_key: str = ""
    gemini_live_model: str = "gemini-3.8-live"
    gemini_live_api_version: str = "v1alpha"
    gemini_analysis_model: str = "gemini-3.8-flash"
    gemini_audio_in_inr_per_min: float = 0.45
    gemini_audio_out_inr_per_min: float = 1.60

    default_telephony_provider: str = "exotel"

    exotel_account_sid: str = ""
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_subdomain: str = "api.exotel.com"
    exotel_caller_id: str = ""

    plivo_auth_id: str = ""
    plivo_auth_token: str = ""
    plivo_caller_id: str = ""

    vobiz_api_key: str = ""
    vobiz_api_secret: str = ""
    vobiz_caller_id: str = ""

    telephony_webhook_secret: str = ""

    india_outbound_start_hour_ist: int = 9
    india_outbound_end_hour_ist: int = 20
    default_duplicate_call_cooldown_minutes: int = 120

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def public_ws_base_url(self) -> str:
        base = self.public_base_url.rstrip("/")
        if base.startswith("https://"):
            return "wss://" + base[len("https://") :]
        if base.startswith("http://"):
            return "ws://" + base[len("http://") :]
        return base


@lru_cache
def get_settings() -> Settings:
    return Settings()
