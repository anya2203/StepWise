from pathlib import Path
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(BACKEND_ROOT / ".env"), str(PROJECT_ROOT / ".env")],
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_hint_model: str = "gemini-3.5-flash-lite"
    stepwise_db_path: str = str(BACKEND_ROOT / "data" / "stepwise.db")
    stepwise_uploads_dir: str = str(BACKEND_ROOT / "data" / "uploads")
    low_confidence_threshold: float = 0.80
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())


settings = Settings()
