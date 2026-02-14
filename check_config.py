"""
check_config.py
----------------
Utility to validate Gmail-related configuration for the backend.

Usage:
    cd backend
    python check_config.py

This script:
- Imports `get_settings()` from `backend/config.py` (expects to be run from
  the `backend` directory or with `PYTHONPATH` set so `config` is importable).
- Prints Gmail settings with the app password masked.
- Checks whether the `credentials.json` and `token.json` files exist.
- Exits with code 0 on success, 1 on failure.

The script is intentionally defensive and prints clear instructions when
imports fail or files are missing.
"""

import os
import sys
import json
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(message)s")
LOGGER = logging.getLogger("check_config")


def mask_secret(secret: str, show: int = 4) -> str:
    """Mask a secret leaving the last `show` characters visible.

    Examples:
        mask_secret('abcdefg') -> '***defg' (if show=4)
    """
    if not secret:
        return ""
    try:
        s = str(secret)
        if len(s) <= show:
            return "*" * len(s)
        return "*" * (len(s) - show) + s[-show:]
    except Exception:
        return "***"


def main() -> int:
    # Make importing `config` robust: ensure this script works when executed
    # from the `backend` directory or from the project root.
    try:
        # If running from repo root: add backend dir to sys.path
        backend_dir = Path(__file__).resolve().parent
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))

        from config import get_settings
    except Exception as exc:
        LOGGER.error("Failed to import settings: %s", exc)
        LOGGER.error("Run this script from the `backend` directory or ensure `backend` is on PYTHONPATH.")
        return 1

    try:
        settings = get_settings()
    except Exception as exc:
        LOGGER.exception("Failed to load settings: %s", exc)
        return 1

    # Gather Gmail-related settings
    gmail_address = getattr(settings, "GMAIL_ADDRESS", None)
    gmail_app_password = getattr(settings, "GMAIL_APP_PASSWORD", None)
    gmail_scopes = getattr(settings, "GMAIL_SCOPES", None)
    gmail_token_file = getattr(settings, "GMAIL_TOKEN_FILE", None)
    gmail_credentials_file = getattr(settings, "GMAIL_CREDENTIALS_FILE", None)

    # Print settings (mask the password)
    LOGGER.info("Gmail configuration summary:")
    LOGGER.info("  GMAIL_ADDRESS: %s", gmail_address or "(not set)")
    LOGGER.info("  GMAIL_APP_PASSWORD: %s", mask_secret(gmail_app_password))
    LOGGER.info("  GMAIL_SCOPES: %s", json.dumps(gmail_scopes, ensure_ascii=False))
    LOGGER.info("  GMAIL_CREDENTIALS_FILE: %s", gmail_credentials_file or "(not set)")
    LOGGER.info("  GMAIL_TOKEN_FILE: %s", gmail_token_file or "(not set)")

    ok = True

    # Check credentials file
    if not gmail_credentials_file:
        LOGGER.error("ERROR: GMAIL_CREDENTIALS_FILE is not configured.")
        ok = False
    else:
        cred_path = Path(gmail_credentials_file)
        if not cred_path.exists():
            LOGGER.error("ERROR: credentials file not found at %s", cred_path)
            ok = False
        else:
            LOGGER.info("OK: found credentials file at %s", cred_path)

    # Check token file (token may not exist until OAuth is run)
    if not gmail_token_file:
        LOGGER.error("ERROR: GMAIL_TOKEN_FILE is not configured.")
        ok = False
    else:
        token_path = Path(gmail_token_file)
        if token_path.exists():
            LOGGER.info("OK: found token file at %s", token_path)
        else:
            LOGGER.warning(
                "WARNING: token file not found at %s. Run the OAuth flow to create it.", token_path
            )

    if ok:
        LOGGER.info("All required Gmail settings are present (except optional token).")
        return 0
    else:
        LOGGER.error("One or more configuration errors detected. See messages above.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
from backend.config import get_settings
import os

def check_settings():
    settings = get_settings()
    print(f"DATABASE_URL from settings: {settings.database_url}")
    # Don't print the whole password, just checks if it contains expected parts
    if "Question%40234%24%249" in settings.database_url:
        print("Password part looks correctly encoded in settings.")
    elif "Question@234" in settings.database_url:
        print("Password part NOT encoded in settings.")
    else:
        print("Password part looks mangled or different.")

if __name__ == "__main__":
    check_settings()
