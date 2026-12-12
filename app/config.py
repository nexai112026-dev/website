from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(raw_url: str) -> str:
    """Ensure Postgres URLs use the psycopg v3 SQLAlchemy driver."""
    url = (raw_url or "").strip()
    if not url:
        return "sqlite:///./nexai_dev.db"
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NexAi Technologies"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-nexai-secret-key-change-before-production-deployment"
    COOKIE_SECURE: bool = False

    DATABASE_URL: str = "postgresql://neondb_owner:npg_h6JFyQ4Olsdn@ep-young-truth-bbwf0f6b-pooler.c-15.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require"

    SEED_DEFAULT_USERS: bool = True
    ADMIN_EMAIL: str = "admin@nexaiedu.in"
    ADMIN_PASSWORD: str = "Admin@NexAi2026"
    ADMIN_NAME: str = "Dharshini (Admin)"
    EMPLOYEE_EMAIL: str = "support@nexaiedu.in"
    EMPLOYEE_PASSWORD: str = "support@NexAi2026"
    EMPLOYEE_NAME: str = "Prakash (Support)"

    # Email / SMTP settings (set SMTP_HOST & credentials to enable student confirmation emails)
    PUBLIC_BASE_URL: str = "https://nexaiedu.in"
    SMTP_HOST: str = "smtp.hostinger.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = "deva@nexaiedu.in"
    SMTP_PASSWORD: str = "NexAi123!"
    SMTP_FROM_EMAIL: str = "inquiries@nexaiedu.in"
    SMTP_FROM_NAME: str = "NexAi Technologies"
    INQUIRIES_EMAIL: str = "inquiries@nexaiedu.in"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False

    @property
    def email_enabled(self) -> bool:
        return bool(self.SMTP_HOST.strip())

    @property
    def resolved_database_url(self) -> str:
        return normalize_database_url(self.DATABASE_URL)

    @property
    def is_postgres(self) -> bool:
        return self.resolved_database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
