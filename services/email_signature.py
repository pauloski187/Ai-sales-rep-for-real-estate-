from __future__ import annotations

from backend.database.models import AgentProfile


def generate_email_signature(profile: AgentProfile | None) -> str:
    """Generate lightweight HTML email signature from agent profile."""
    if profile is None:
        return "<p>Regards,<br>RealtyFlow AI</p>"

    name = (profile.full_name or "RealtyFlow AI").strip()
    title = (profile.title or "Real Estate Agent").strip()
    agency = (profile.agency_name or "").strip()
    phone = (profile.phone or "").strip()
    email = (profile.email or "").strip()
    license_number = (profile.license_number or "").strip()

    lines = [f"<strong>{name}</strong>", title]
    if agency:
        lines.append(agency)
    if phone:
        lines.append(f"Phone: {phone}")
    if email:
        lines.append(f"Email: {email}")
    if license_number:
        lines.append(f"License: {license_number}")

    return "<p style='margin-top:16px'>" + "<br>".join(lines) + "</p>"

