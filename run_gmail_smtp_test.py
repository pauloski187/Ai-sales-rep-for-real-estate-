from backend.config import get_settings
from backend.services.gmail_service import send_email_smtp
import sys


def main() -> None:
    settings = get_settings()

    to = settings.GMAIL_ADDRESS
    subject = "[RealtyFlow AI] SMTP test email"
    body = "This is a test email sent via SMTP using an app password.\n\nIf you received this, SMTP fallback works."

    smtp_host = "smtp.gmail.com"
    smtp_port = 587

    print(f"Sending test email to {to} via {smtp_host}:{smtp_port}...")

    result = send_email_smtp(
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        username=settings.GMAIL_ADDRESS,
        app_password=settings.GMAIL_APP_PASSWORD,
        to=to,
        subject=subject,
        body=body,
    )

    print("Send result:", result)
    if result.get("status") != "OK":
        print("SMTP test failed.")
        sys.exit(1)
    print("SMTP test succeeded.")


if __name__ == "__main__":
    main()
