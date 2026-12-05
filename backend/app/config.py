from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")

    app_name: str = "InkBridge API"
    cors_origins: str = "http://localhost:3000"

    # Database: SQLite locally, Supabase Postgres in production
    # e.g. postgresql+psycopg://postgres.<ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'inkbridge.db'}"

    # Supabase (Auth + Storage). When unset, the API runs in single-user dev mode with local storage.
    supabase_url: str | None = None
    supabase_service_role_key: str | None = None
    supabase_jwt_secret: str | None = None  # legacy HS256 secret; JWKS is used when absent
    supabase_bucket: str = "documents"
    local_storage_dir: Path = BASE_DIR / "data" / "uploads"

    # OCR
    ocr_provider: Literal["google", "openai", "demo"] = "demo"
    google_project_id: str | None = None
    google_location: str = "us"  # "us" or "eu"
    google_processor_id: str | None = None  # a Form Parser processor (tables + handwriting)
    google_application_credentials: str | None = None  # path to service-account JSON

    # AI extraction (optional): repairs low-confidence rows, structures text when no table is found,
    # and suggests field mappings the rules engine cannot resolve.
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1"
    llm_repair: bool = True

    # Review
    review_confidence_threshold: float = 0.80
    max_image_side: int = 3000

    @property
    def auth_enabled(self) -> bool:
        return bool(self.supabase_url)

    @property
    def openai_enabled(self) -> bool:
        return bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
