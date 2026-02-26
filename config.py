from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "RealtyFlow AI"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = Field(default="sqlite:///./realtyflow.db")

    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.1-70b-versatile"
    CHAT_AGENT_TIMEOUT_SECONDS: int = 30

    CHROMA_PERSIST_DIR: str = "./data/chroma"
    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"

    CAL_API_KEY: str = ""
    CAL_EVENT_TYPE_ID: int = 0
    CAL_TIMEZONE: str = "America/Chicago"

    CORS_ORIGINS: List[str] = Field(
        default=[
            "https://realtyflow-frontend.onrender.com",
            "http://localhost:5173",
            "http://localhost:3000",
        ]
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
