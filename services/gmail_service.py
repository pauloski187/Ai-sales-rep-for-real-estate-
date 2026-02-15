"""gmail_service
=================

Gmail helpers that implement OAuth2 authentication and common operations
using `google-api-python-client`.

This module loads Gmail configuration from `backend/config.py` via
`get_settings()` and expects the following settings to be configured:
- `GMAIL_CREDENTIALS_FILE`: path to OAuth client credentials (credentials.json)
- `GMAIL_TOKEN_FILE`: path to store token.json
- `GMAIL_SCOPES`: list of OAuth scopes
- `GMAIL_ADDRESS`: default sender address

The module exposes the following primary functions:
- `authenticate_gmail()` -> authenticated Gmail `service` object
- `get_unread_emails(max_results)` -> list of message dicts
- `send_email(to, subject, body)` -> bool
- `mark_as_read(message_id)` -> bool

All API calls are guarded with try/except and use logging. The functions
return production-friendly types (None/False/empty list) on failure instead
of raising unhandled exceptions.
"""

from __future__ import annotations

import os
import sys
import time
import json
import logging
import base64
from typing import List, Dict, Optional, Any
from datetime import datetime
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
import smtplib
from typing import Tuple

import resend

from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from backend.config import get_settings


LOGGER = logging.getLogger(__name__)
if not LOGGER.handlers:
    logging.basicConfig(level=logging.INFO)


def _get_settings() -> Any:
    """Return cached settings instance from backend.config.get_settings()."""
    return get_settings()


def authenticate_gmail() -> Optional[Any]:
    """
    Authenticate with Gmail and return a `googleapiclient.discovery.Resource`
    service object or None on failure.

    The function will:
    - Load `GMAIL_CREDENTIALS_FILE` and `GMAIL_TOKEN_FILE` paths from
      `backend.config.Settings`.
    - Try to load existing credentials from token file and refresh if expired.
    - If no valid credentials, run the local OAuth flow to obtain new tokens
      and save them to the token file.

    Returns:
        googleapiclient.discovery.Resource | None

    Example:
        >>> service = authenticate_gmail()
        >>> if service:
        ...     print('OK')
    """
    settings = _get_settings()
    creds: Optional[Credentials] = None

    credentials_path = getattr(settings, "GMAIL_CREDENTIALS_FILE", None)
    token_path = getattr(settings, "GMAIL_TOKEN_FILE", "token.json")
    scopes = getattr(settings, "GMAIL_SCOPES", [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.modify",
    ])

    try:
        # Load token if present
        if credentials_path is None:
            LOGGER.error("GMAIL_CREDENTIALS_FILE is not configured in settings")
            return None

        if os.path.exists(token_path):
            try:
                with open(token_path, "r", encoding="utf-8") as f:
                    token_data = json.load(f)
                creds = Credentials.from_authorized_user_info(token_data, scopes)
            except Exception:
                LOGGER.exception("Failed to load token file; will run OAuth flow")
                creds = None

        # Refresh if needed
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                # persist refreshed token
                with open(token_path, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
                LOGGER.info("Refreshed expired Gmail token")
            except Exception:
                # On servers, don't hard-fail the whole process; we'll fall back
                # to the non-interactive behavior below.
                LOGGER.exception("Failed to refresh token; token may require re-auth")
                creds = None

        # If no valid credentials, run flow (LOCAL ONLY)
        if not creds or not creds.valid:
            if not os.path.exists(credentials_path):
                LOGGER.error("Credentials file not found: %s", credentials_path)
                return None

            # Render/servers can't open a browser for OAuth. Only allow this flow
            # on a developer machine unless explicitly enabled.
            environment = (getattr(settings, "environment", "") or os.getenv("ENVIRONMENT", "")).strip().lower()
            allow_local_oauth = os.getenv("GMAIL_ALLOW_LOCAL_OAUTH", "").strip().lower() in ["1", "true", "yes"]
            is_interactive = bool(getattr(sys.stdin, "isatty", lambda: False)())
            if environment in ["production", "prod"] or not is_interactive:
                if not allow_local_oauth:
                    LOGGER.error(
                        "Gmail OAuth flow required but disabled in this environment. "
                        "Provide a valid token.json/refresh_token or set GMAIL_ALLOW_LOCAL_OAUTH=true locally."
                    )
                    return None

            LOGGER.info("Starting Gmail OAuth flow using %s", credentials_path)
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, scopes)
            creds = flow.run_local_server(port=0)
            # Save credentials
            try:
                with open(token_path, "w", encoding="utf-8") as f:
                    f.write(creds.to_json())
                LOGGER.info("Saved Gmail token to %s", token_path)
            except Exception:
                LOGGER.warning("Failed to save token to %s (continuing without persisting)", token_path, exc_info=True)

        service = build("gmail", "v1", credentials=creds)
        LOGGER.info("Authenticated Gmail service ready")
        return service

    except Exception as exc:
        LOGGER.exception("authenticate_gmail failed: %s", exc)
        return None


def _decode_base64_data(data: str) -> str:
    """
    Decode base64 (urlsafe) encoded message data from Gmail API and return
    a UTF-8 string. Gmail uses URL-safe base64 encoding.
    """
    try:
        # Data may be URL-safe base64
        decoded_bytes = base64.urlsafe_b64decode(data + "===")
        return decoded_bytes.decode("utf-8", errors="replace")
    except Exception:
        LOGGER.exception("Failed to decode base64 data")
        return ""


def _extract_text_from_payload(payload: Dict[str, Any]) -> str:
    """
    Recursively extract text/plain from a message payload. If text/plain is
    not found, fall back to first available part or the snippet.

    The payload structure can be nested (parts within parts) so we walk
    the tree recursively.
    """
    # If payload contains direct body data (no parts)
    if payload.get("body", {}).get("data"):
        return _decode_base64_data(payload["body"]["data"])

    parts = payload.get("parts") or []

    for part in parts:
        mime = part.get("mimeType", "")
        if mime == "text/plain" and part.get("body", {}).get("data"):
            return _decode_base64_data(part["body"]["data"])

    # Recurse into nested parts
    for part in parts:
        text = _extract_text_from_payload(part)
        if text:
            return text

    # No body found
    return ""


def _parse_headers(headers: List[Dict[str, str]]) -> Dict[str, str]:
    return {h.get("name", ""): h.get("value", "") for h in headers}


def get_unread_emails(max_results: int = 10) -> List[Dict[str, Any]]:
    """
    Fetch unread messages from the user's inbox.

    Args:
        max_results: Maximum number of messages to return.

    Returns:
        List[Dict]: Each dict contains keys: message_id, sender_email,
                    sender_name, subject, body, received_at (datetime), thread_id.

    On error returns an empty list.

    Example:
        >>> msgs = get_unread_emails(5)
        >>> for m in msgs:
        ...     print(m['subject'], m['sender_email'])
    """
    service = authenticate_gmail()
    if service is None:
        return []

    try:
        messages_res = service.users().messages().list(userId="me", q="is:unread", maxResults=max_results).execute()
        messages = messages_res.get("messages", []) or []
        out: List[Dict[str, Any]] = []

        for m in messages:
            msg_id = m.get("id")
            thread_id = m.get("threadId")
            try:
                # Fetch full message
                msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
                payload = msg.get("payload", {})
                headers = _parse_headers(payload.get("headers", []))

                from_header = headers.get("From", "")
                # Try to split name and email
                sender_name = ""
                sender_email = from_header
                if "<" in from_header and ">" in from_header:
                    try:
                        name_part, email_part = from_header.rsplit("<", 1)
                        sender_name = name_part.strip().strip('"')
                        sender_email = email_part.strip().strip("> ")
                    except Exception:
                        sender_email = from_header

                subject = headers.get("Subject", "")
                date_raw = headers.get("Date")
                received_at: Optional[datetime] = None
                if date_raw:
                    try:
                        received_at = parsedate_to_datetime(date_raw)
                    except Exception:
                        LOGGER.exception("Failed to parse date header for message %s", msg_id)

                body = _extract_text_from_payload(payload)

                out.append({
                    "message_id": msg_id,
                    "thread_id": thread_id,
                    "sender_email": sender_email,
                    "sender_name": sender_name,
                    "subject": subject,
                    "body": body,
                    "received_at": received_at,
                })

                LOGGER.info("Fetched message %s subject=%s", msg_id, subject)

            except HttpError as he:
                status = getattr(he, "status_code", None)
                LOGGER.error("HttpError fetching message %s: %s", msg_id, he)
                # Rate limit handling: if 429, backoff and continue
                if status == 429:
                    LOGGER.warning("Rate limited when fetching message %s; sleeping briefly", msg_id)
                    time.sleep(2)
                continue
            except Exception:
                LOGGER.exception("Unexpected error reading message %s", msg_id)
                continue

        return out

    except HttpError as he:
        LOGGER.exception("Gmail API HttpError listing messages: %s", he)
        return []
    except Exception as exc:
        LOGGER.exception("get_unread_emails failed: %s", exc)
        return []


def send_email(to: str, subject: str, body: str) -> bool:
    """
    Send an email using the configured provider.

    Providers:
    - `gmail_api` (free): send from your Gmail account using OAuth token.
    - `resend`: send via Resend API (requires verified domain to email real clients).

    Configure with env var:
    - `EMAIL_SEND_PROVIDER=gmail_api|resend`
    Default: `gmail_api`
    """
    provider = (os.getenv("EMAIL_SEND_PROVIDER") or "gmail_api").strip().lower()
    if provider == "resend":
        return send_email_resend(to_email=to, subject=subject, body=body)
    return send_email_gmail_api(to=to, subject=subject, body=body)


def send_email_gmail_api(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email using the Gmail API."""
    service = authenticate_gmail()
    if service is None:
        return False

    settings = _get_settings()
    from_addr = getattr(settings, "GMAIL_ADDRESS", None) or "paulolusola0@gmail.com"

    try:
        msg = EmailMessage()
        msg["From"] = from_addr
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        send_body = {"raw": raw}

        sent = service.users().messages().send(userId="me", body=send_body).execute()
        message_id = sent.get("id")
        LOGGER.info("Gmail API sent message %s to %s", message_id, to)
        return True
    except HttpError as he:
        LOGGER.exception("Gmail API HttpError when sending email: %s", he)
        return False
    except Exception as exc:
        LOGGER.exception("send_email_gmail_api failed: %s", exc)
        return False

def send_email_resend(
    to_email: str,
    subject: str,
    body: str,
    from_email: str = "onboarding@resend.dev",
    from_name: str = "RealtyFlow AI",
) -> bool:
    """
    Send email using Resend API.

    Args:
        to_email: Recipient email address
        subject: Email subject line
        body: Email body (HTML or plain text)
        from_email: Sender email (default uses Resend's domain)
        from_name: Sender display name

    Returns:
        True if sent successfully, False otherwise
    """
    try:
        api_key = os.getenv("RESEND_API_KEY", "").strip()
        if not api_key:
            LOGGER.error("RESEND_API_KEY not set in environment")
            return False

        resend.api_key = api_key

        env_from_email = os.getenv("RESEND_FROM_EMAIL", "").strip()
        if env_from_email:
            from_email = env_from_email

        from_address = f"{from_name} <{from_email}>"

        params = {
            "from": from_address,
            "to": [to_email],
            "subject": subject,
            "html": body,
        }

        response = resend.Emails.send(params)
        if response and isinstance(response, dict) and response.get("id"):
            LOGGER.info("Email sent via Resend to %s (id=%s)", to_email, response.get("id"))
            return True

        LOGGER.error("Resend returned unexpected response: %r", response)
        return False

    except Exception as e:
        LOGGER.error("Resend send failed: %s", e, exc_info=True)
        return False


def send_email_smtp(
    smtp_host: str,
    smtp_port: int,
    username: str,
    app_password: str,
    to: str,
    subject: str,
    body: str,
) -> Dict[str, Any]:
    """
    Send a plain-text email using SMTP (fallback) with an app password.

    Returns a dict with `status` == 'OK' on success, or `status` == 'ERR'
    and `error` on failure.
    """
    try:
        msg = EmailMessage()
        msg["From"] = username
        msg["To"] = to
        msg["Subject"] = subject
        msg.set_content(body)

        # Standard STARTTLS SMTP for Gmail
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(username, app_password)
            smtp.send_message(msg)

        LOGGER.info("SMTP sent message to %s via %s", to, smtp_host)
        return {"status": "OK"}
    except Exception as exc:
        LOGGER.exception("send_email_smtp failed: %s", exc)
        return {"status": "ERR", "error": str(exc)}


def mark_as_read(message_id: str) -> bool:
    """
    Mark a message as read by removing the `UNREAD` label.

    Returns True on success, False on failure.
    """
    service = authenticate_gmail()
    if service is None:
        return False

    try:
        service.users().messages().modify(userId="me", id=message_id, body={"removeLabelIds": ["UNREAD"]}).execute()
        LOGGER.info("Marked message %s as read", message_id)
        return True
    except HttpError as he:
        LOGGER.exception("Gmail API HttpError when marking read %s: %s", message_id, he)
        return False
    except Exception as exc:
        LOGGER.exception("mark_as_read failed for %s: %s", message_id, exc)
        return False


__all__ = [
    "authenticate_gmail",
    "get_unread_emails",
    "send_email",
    "send_email_gmail_api",
    "send_email_resend",
    "send_email_smtp",
    "mark_as_read",
]
