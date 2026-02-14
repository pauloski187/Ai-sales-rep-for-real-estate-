"""Test Resend integration.

Usage:
  RESEND_API_KEY=... python3 test_resend.py
"""

import os

import resend


def main() -> int:
    print("Testing Resend API")

    api_key = os.getenv("RESEND_API_KEY", "").strip()
    if not api_key:
        print("RESEND_API_KEY not set in environment")
        return 1

    print(f"API Key found: {api_key[:10]}...")
    resend.api_key = api_key

    from_email = os.getenv("RESEND_FROM_EMAIL", "onboarding@resend.dev").strip()
    print(f"From email: {from_email}")

    to_email = input("Enter your email address for test: ").strip()
    if not to_email:
        print("No recipient entered")
        return 1

    params = {
        "from": f"RealtyFlow Test <{from_email}>",
        "to": [to_email],
        "subject": "RealtyFlow Test Email via Resend",
        "html": "<h1>Success!</h1><p>This is a test email from RealtyFlow AI using Resend.</p>",
    }

    try:
        response = resend.Emails.send(params)
        msg_id = (response or {}).get("id")
        if not msg_id:
            print(f"Unexpected response: {response!r}")
            return 1
        print("Email sent successfully")
        print(f"Message ID: {msg_id}")
        print(f"Check your inbox at {to_email} (and spam)")
        return 0
    except Exception as e:
        print(f"Failed to send: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

