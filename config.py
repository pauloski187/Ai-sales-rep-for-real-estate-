import os
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory of the current file
current_dir = os.path.dirname(os.path.abspath(__file__))
env_file_path = os.path.join(current_dir, ".env")

class Settings(BaseSettings):
    # Field names can be lowercase, pydantic-settings handles env matching
    groq_api_key: str = ""
    environment: str = "development"
    
    # Database Settings
    supabase_url: str = ""
    supabase_key: str = ""
    database_url: str = ""
    
    # Cal.com Calendar Integration Settings
    cal_api_key: str = ""
    cal_event_type_id: int = 0

    # Gmail integration settings
    GMAIL_ADDRESS: str = "paulolusola0@gmail.com"
    GMAIL_APP_PASSWORD: str = ""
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
    
    # Groq API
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
