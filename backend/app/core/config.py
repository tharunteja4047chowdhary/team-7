from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV) if ROOT_ENV.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PrivacyGuard"
    APP_VERSION: str = "1.0.0"
    DATABASE_URL: str = "sqlite:///./privacyguard.db"
    JWT_SECRET: str = "privacyguard-local-dev-jwt-secret-change-in-prod-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    CREDENTIALS_ENCRYPTION_KEY: str = "cHJpdmFjeWd1YXJkLWZlcm5ldC1rZXktZGVtby0yMDI2IQ=="

    NEXT_PUBLIC_SUPABASE_URL: str = ""
    NEXT_PUBLIC_SUPABASE_ANON_KEY: str = ""
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: str = ""
    SUPABASE_PROJECT_REF: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""

    PRIVACYGUARD_DEMO_MODE: bool = True
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    REDIS_URL: str = ""
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@privacyguard.local"

    API_RATE_LIMIT_PER_MIN: int = 120

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(
            self.NEXT_PUBLIC_SUPABASE_URL
            and self.NEXT_PUBLIC_SUPABASE_ANON_KEY
            and "<your-project-ref>" not in self.NEXT_PUBLIC_SUPABASE_URL
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()
