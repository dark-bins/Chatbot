from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_log_level: str = "INFO"
    app_secret_key: str = "change_me"
    store_name: str = "AppyFyStore"
    public_base_url: str = "http://localhost:8000"

    # WaSenderAPI
    wasender_api_key: str = ""
    wasender_session_id: str = "valentina"
    wasender_webhook_secret: str = ""
    wasender_api_base: str = "https://wasenderapi.com/api"

    # Admin
    admin_phones: str = ""  # comma-separated, e.g. "584128503091,584264656373"

    @property
    def admin_phone_list(self) -> List[str]:
        if not self.admin_phones:
            return []
        return [p.strip() for p in self.admin_phones.split(",") if p.strip()]

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/db/chatbot.db"

    # Redis / ARQ
    redis_url: str = "redis://localhost:6379"

    # AI — DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    ai_model: str = "deepseek-chat"
    ai_max_tokens: int = 1024
    ai_enabled: bool = True

    # AI — Groq Whisper
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "whisper-large-v3-turbo"

    # Bot persona
    bot_name: str = "Valentina"
    bot_currency: str = "USDT"
    bot_country: str = "Venezuela"

    # Payment — Pago Móvil
    pago_movil_phone: str = ""
    pago_movil_bank: str = ""
    pago_movil_cedula: str = ""

    # Payment — Binance P2P
    binance_email: str = ""

    # Payment — Zinli
    zinli_email: str = ""

    # Payment — Zelle
    zelle_email: str = ""

    # Exchange rates (fallback if scraping fails)
    tasa_bcv: float = 40.0
    tasa_usdt: float = 41.5
    tasa_eur: float = 1.08


@lru_cache
def get_settings() -> Settings:
    return Settings()
