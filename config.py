import os
from functools import lru_cache
from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory of the current file
current_dir = os.path.dirname(os.path.abspath(__file__))
env_file_path = os.path.join(current_dir, ".env")

class Settings(BaseSettings):
    # Field names can be lowercase, pydantic-settings handles env matching
    # Accept either GROQ_API_KEY (common) or groq_api_key (legacy) from env.
    groq_api_key: str = Field(default="", validation_alias=AliasChoices("groq_api_key", "GROQ_API_KEY"))
    environment: str = "development"
    
    # Database Settings
    supabase_url: str = ""
    supabase_key: str = ""
    database_url: str = ""
    
    # Cal.com Calendar Integration Settings
    cal_api_key: str = ""
    cal_event_type_id: int = 0

    # Gmail integration settings
    # NOTE: Storing secrets in source is not recommended. These defaults
    # reflect the user's request; consider using environment variables
    # or a secrets manager in production.
    GMAIL_ADDRESS: str = "paulolusola0@gmail.com"
    # IMAP/SMTP app password (for `GMAIL_READ_MODE=imap` flow).
    # This must be provided via environment/secrets in production.
    GMAIL_APP_PASSWORD: str = Field(default="", validation_alias=AliasChoices("GMAIL_APP_PASSWORD", "gmail_app_password"))
    # Option C (no OAuth): read via IMAP and send via SMTP app password.
    GMAIL_IMAP_HOST: str = "imap.gmail.com"
    GMAIL_IMAP_PORT: int = 993
    GMAIL_SMTP_HOST: str = "smtp.gmail.com"
    GMAIL_SMTP_PORT: int = 587
    GMAIL_SCOPES: List[str] = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.modify",
    ]
    # Default paths for saving token and credentials; relative to backend dir
    GMAIL_TOKEN_FILE: str = os.path.join(current_dir, "token.json")
    GMAIL_CREDENTIALS_FILE: str = os.path.join(current_dir, "credentials.json")
    
    # Deprecated: kept for backwards compatibility if code still references it.
    # Prefer using `groq_api_key` which accepts both env keys.
    GROQ_API_KEY: str = ""
    
    # Agent Info
    AGENT_NAME: str = "Paul Olusola"
    AGENT_COMPANY: str = "RealtyFlow AI"
    AGENT_EMAIL: str = "paulolusola0@gmail.com"
    AGENT_PHONE: str = "+234 XXX XXX XXXX"
    AGENT_TITLE: str = "Real Estate Agent"

    # Configuration to load from .env file
    model_config = SettingsConfigDict(
        env_file=env_file_path, 
        env_file_encoding="utf-8", 
        extra="ignore"
    )

@lru_cache()
def get_settings():
    return Settings()
