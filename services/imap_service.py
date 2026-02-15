"""imap_service
==============

Minimal IMAP helpers for Gmail.

Used for production email polling when OAuth (Gmail API) is not desired.
Requires:
- GMAIL_ADDRESS (or IMAP_USER)
- GMAIL_APP_PASSWORD
"""

from __future__ import annotations

import imaplib
import logging
import email
from email.message import Message
from email.header import decode_header
from email.utils import parseaddr
from typing import Optional, List, Dict, Any, Tuple


LOGGER = logging.getLogger(__name__)

def _quote_imap_string(value: str) -> str:
    """Quote a string for IMAP commands.

    IMAP servers (including Gmail) will treat spaces as separators unless the
    string is quoted. This prevents errors like:
      BAD [b'Could not parse command']
    """
    if value is None:
        return '""'
    # Avoid nested quoting; keep it simple and safe.
    cleaned = str(value).replace('"', "").strip()
    return f"\"{cleaned}\""


def _decode_mime_header(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out: list[str] = []
    for chunk, enc in parts:
        if isinstance(chunk, bytes):
            try:
                out.append(chunk.decode(enc or "utf-8", errors="replace"))
            except Exception:
                out.append(chunk.decode("utf-8", errors="replace"))
        else:
            out.append(str(chunk))
    return "".join(out).strip()


def _extract_text(msg: Message) -> str:
    # Prefer text/plain; fall back to first textual part.
    if msg.is_multipart():
        plain: list[str] = []
        html: list[str] = []
        for part in msg.walk():
            ctype = (part.get_content_type() or "").lower()
            disp = (part.get("Content-Disposition") or "").lower()
            if "attachment" in disp:
                continue
            if ctype not in ("text/plain", "text/html"):
                continue
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except Exception:
                text = payload.decode("utf-8", errors="replace")
            text = text.strip()
            if not text:
                continue
            if ctype == "text/plain":
                plain.append(text)
            else:
                html.append(text)
        if plain:
            return "\n\n".join(plain).strip()
        if html:
            return "\n\n".join(html).strip()
        return ""

    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace").strip()
    except Exception:
        return payload.decode("utf-8", errors="replace").strip()


class ImapClient:
    def __init__(self, host: str, port: int, username: str, app_password: str):
        self.host = host
        self.port = int(port)
        self.username = username
        self.app_password = app_password
        self._imap: Optional[imaplib.IMAP4_SSL] = None

    def __enter__(self) -> "ImapClient":
        self._imap = imaplib.IMAP4_SSL(self.host, self.port)
        self._imap.login(self.username, self.app_password)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._imap is not None:
                self._imap.logout()
        finally:
            self._imap = None

    @property
    def imap(self) -> imaplib.IMAP4_SSL:
        if self._imap is None:
            raise RuntimeError("IMAP client not connected")
        return self._imap

    def list_unseen(
        self,
        mailbox: str = "INBOX",
        limit: int = 10,
        gmail_query: Optional[str] = None,
        since_date: Optional[str] = None,
    ) -> List[str]:
        """Return message UIDs for unseen mail.

        If `gmail_query` is provided, use Gmail's IMAP extension `X-GM-RAW`
        to match the Gmail web UI (example: `in:inbox is:unread`).

        If `since_date` is provided (IMAP date like '15-Jan-2026'), enforce a
        date filter so ancient unread emails do not starve new ones.
        """
        typ, _ = self.imap.select(mailbox)
        if typ != "OK":
            LOGGER.error("Failed to select mailbox %s: %s", mailbox, typ)
            return []

        criteria: list[str] = ["UNSEEN"]
        if since_date:
            criteria += ["SINCE", since_date]

        # Gmail queries contain spaces; must be quoted or Gmail returns BAD.
        if gmail_query:
            try:
                typ, data = self.imap.uid("SEARCH", None, "X-GM-RAW", _quote_imap_string(gmail_query))
            except imaplib.IMAP4.error:
                LOGGER.exception("X-GM-RAW search failed; falling back to UNSEEN")
                typ, data = "NO", [b""]
        else:
            typ, data = "NO", [b""]

        if typ != "OK":
            try:
                typ, data = self.imap.uid("SEARCH", None, *criteria)
            except imaplib.IMAP4.error:
                LOGGER.exception("IMAP SEARCH failed (criteria=%s)", criteria)
                return []

        if typ != "OK" or not data or not data[0]:
            return []
        uids = data[0].decode("utf-8", errors="replace").split()
        # Prefer newest UIDs when limiting so recent mail is not starved.
        lim = max(0, int(limit))
        if lim:
            return uids[-lim:]
        return uids

    def fetch_message(self, uid: str) -> Dict[str, Any]:
        typ, data = self.imap.uid("FETCH", uid, "(RFC822)")
        if typ != "OK" or not data:
            raise RuntimeError(f"Failed to fetch message uid={uid}: {typ}")
        raw = data[0][1]
        msg = email.message_from_bytes(raw)
        from_name, from_email = parseaddr(msg.get("From", "") or "")
        subject = _decode_mime_header(msg.get("Subject", "") or "")
        date_str = (msg.get("Date", "") or "").strip()
        body = _extract_text(msg)
        return {
            "uid": uid,
            "sender_name": _decode_mime_header(from_name or ""),
            "sender_email": (from_email or "").strip(),
            "subject": subject,
            "date": date_str,
            "body": body,
        }

    def mark_processed(self, uid: str, label: str = "REALTY_PROCESSED") -> None:
        # Mark as seen.
        self.imap.uid("STORE", uid, "+FLAGS", "(\\Seen)")
        # Add a Gmail label if supported.
        try:
            self.imap.uid("STORE", uid, "+X-GM-LABELS", f"({label})")
        except Exception:
            LOGGER.debug("X-GM-LABELS not supported for uid=%s", uid)
