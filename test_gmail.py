"""Integration test runner for `backend.services.gmail_service`.

Run this from the `backend` directory:

    python test_gmail.py

The script runs four tests in order: Authentication, Read Unread Emails,
Send Test Email, and Mark as Read (optional). It prints clear emoji-marked
results for each step.
"""

import sys
import traceback
from typing import List

from backend.services.gmail_service import (
    authenticate_gmail,
    get_unread_emails,
    send_email,
    mark_as_read,
)


def header(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60 + "\n")


def test_authentication() -> bool:
    header("TEST 1: Authentication")
    try:
        service = authenticate_gmail()
        if service:
            print("✅ Gmail authentication successful")
            return True
        else:
            print("❌ Gmail authentication failed (service is None)")
            return False
    except Exception as exc:
        print("❌ Gmail authentication raised an exception:")
        traceback.print_exc()
        return False


def test_read_unread() -> List[dict]:
    header("TEST 2: Read Unread Emails")
    try:
        messages = get_unread_emails(max_results=5)
        if not messages:
            print("No unread emails found")
            return []

        for msg in messages:
            sender_name = msg.get("sender_name") or ""
            sender_email = msg.get("sender_email") or ""
            subject = msg.get("subject") or "(no subject)"
            received_at = msg.get("received_at")
            body = (msg.get("body") or "").strip().replace("\r", "")
            preview = (body[:150] + "...") if len(body) > 150 else body

            print("---")
            print(f"From: {sender_name} <{sender_email}>")
            print(f"Subject: {subject}")
            print(f"Received: {received_at}")
            print(f"Body Preview: {preview}")
            print("---\n")

        return messages
    except Exception as exc:
        print("❌ Error while reading unread emails:")
        traceback.print_exc()
        return []


def test_send_email() -> bool:
    header("TEST 3: Send Test Email")
    try:
        to_addr = "paulolusola0@gmail.com"
        subject = "RealtyFlow AI - Gmail Integration Test"
        body = (
            "This is an automated test email from RealtyFlow AI Gmail service. "
            "If you receive this, the integration is working! 🎉"
        )
        ok = send_email(to=to_addr, subject=subject, body=body)
        if ok:
            print("✅ Test email sent successfully")
            return True
        else:
            print("❌ Failed to send test email")
            return False
    except Exception:
        print("❌ Exception while sending test email:")
        traceback.print_exc()
        return False


def test_mark_as_read(messages: List[dict]) -> None:
    header("TEST 4: Mark as Read (Optional)")
    if not messages:
        print("No messages to mark as read; skipping.")
        return

    first = messages[0]
    msg_id = first.get("message_id")
    if not msg_id:
        print("Message does not have an ID; skipping.")
        return

    try:
        ok = mark_as_read(msg_id)
        if ok:
            print("✅ Marked message as read")
        else:
            print("❌ Failed to mark message as read")
    except Exception:
        print("❌ Exception while marking message as read:")
        traceback.print_exc()


def main() -> int:
    # Test 1: Authentication
    auth_ok = test_authentication()

    # Test 2: Read Unread Emails
    messages = test_read_unread()

    # Test 3: Send Test Email
    send_ok = test_send_email()

    # Test 4: Mark as Read (Optional)
    test_mark_as_read(messages)

    print("\nAll tests complete.")
    return 0 if auth_ok and send_ok else 1


if __name__ == "__main__":
    sys.exit(main())
