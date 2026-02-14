"""Professional email formatting utilities."""

from backend.config import get_settings


def get_agent_signature() -> str:
    """Generate professional email signature."""
    settings = get_settings()
    return f"""
Best regards,
{settings.AGENT_NAME}
{settings.AGENT_TITLE}
{settings.AGENT_COMPANY}
📧 {settings.AGENT_EMAIL}
📱 {settings.AGENT_PHONE}
""".strip()


def format_booking_confirmation(
    lead_name: str,
    property_address: str,
    date: str,
    time: str,
    booking_link: str,
) -> str:
    """Format a professional booking confirmation email."""
    return f"""Hi {lead_name},

Great news! I've scheduled your property viewing.

📍 Property Address: {property_address}
📅 Date: {date}
⏰ Time: {time}
🔗 Booking Confirmation: {booking_link}

Please confirm if this works for you, and feel free to reach out if you have any questions.

Looking forward to meeting you!

{get_agent_signature()}"""


def format_alternative_times(
    lead_name: str,
    property_address: str,
    requested_time: str,
    alternatives: list,
) -> str:
    """Format email with alternative time slots."""
    alt_text = "\n".join(
        [
            f"• {alt['date']} at {alt['time']} - {alt['booking_link']}"
            for alt in alternatives
        ]
    )

    return f"""Hi {lead_name},

Thank you for your interest in viewing the property at {property_address}.

Unfortunately, {requested_time} is not available. However, I have these alternative times:

{alt_text}

Please let me know which time works best for you, or suggest another time that's convenient.

{get_agent_signature()}"""


def format_general_response(lead_name: str, message: str) -> str:
    """Format a general professional response."""
    return f"""Hi {lead_name},

{message}

{get_agent_signature()}"""
