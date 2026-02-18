import re
from datetime import datetime


EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE_RE = re.compile(r"(\+?\d[\d\-\s()]{7,}\d)")


def find_email(text: str) -> str | None:
    match = EMAIL_RE.search(text or "")
    return match.group(0) if match else None


def find_phone(text: str) -> str | None:
    match = PHONE_RE.search(text or "")
    return match.group(0).strip() if match else None


def utc_now() -> datetime:
    return datetime.utcnow()
