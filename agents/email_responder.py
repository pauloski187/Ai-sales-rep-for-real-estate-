import logging
import re
from datetime import datetime

from backend.agents.lead_qualifier import LeadQualifier
from backend.agents.property_qa import PropertyQAAgent
from backend.config import get_settings
from backend.services.calendar_service import CalendarService
from backend.services.property_matcher import PropertyMatcher
from backend.utils.email_formatter import (
    format_alternative_times,
    format_booking_confirmation,
    format_general_response,
)

LOGGER = logging.getLogger(__name__)


def _extract_requested_datetime(email_body: str, calendar_service: CalendarService) -> datetime | None:
    match = re.search(
        r"\b("
        r"today|tomorrow|next\s+\w+|this\s+\w+|"
        r"[A-Za-z]+\s+\d{1,2}(?:,\s*\d{4})?|"
        r"\d{1,2}/\d{1,2}(?:/\d{2,4})?"
        r")\b\s*(?:at|by|around)?\s*"
        r"(\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\b",
        email_body,
        re.IGNORECASE,
    )
    if not match:
        return None
    return calendar_service.parse_datetime(match.group(1), match.group(2))


def _extract_property_address(lead_info: dict, email_body: str) -> str:
    for key in ("property_address", "location_preference", "location"):
        value = lead_info.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if "lekki" in email_body.lower():
        return "Lekki (exact address to be confirmed)"
    return "Property address to be confirmed"


def _build_slot_booking_link(slot: datetime) -> str:
    settings = get_settings()
    event_type_id = getattr(settings, "cal_event_type_id", 0)
    return (
        "https://cal.com/bookings/new"
        f"?eventTypeId={event_type_id}&start={slot.astimezone().isoformat()}"
    )


def _looks_like_booking_request(email_body: str) -> bool:
    text = (email_body or "").lower()
    patterns = [
        r"\b(book|schedule|arrange|set up)\b.{0,40}\b(view|viewing|tour|visit|showing)\b",
        r"\b(can i|could i|i want to|i would like to)\b.{0,40}\b(view|see|tour|visit)\b",
    ]
    return any(re.search(pat, text, re.IGNORECASE | re.DOTALL) for pat in patterns)


def _strip_wrapper(text: str, lead_name: str) -> str:
    """Remove formatter greeting/signature when composing combined responses."""
    if not text:
        return ""
    lines = [ln for ln in text.strip().splitlines()]
    if lines and lines[0].strip().lower() == f"hi {lead_name.lower()},":
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    for i, ln in enumerate(lines):
        if ln.strip() == "Best regards,":
            lines = lines[:i]
            break
    return "\n".join(lines).strip()


def generate_booking_response(
    lead_info: dict, email_body: str, calendar_service: CalendarService
) -> str:
    """
    Generate intelligent response with Q&A and booking.
    """
    lead_name = lead_info.get("name") or "there"
    lead_email = lead_info.get("email")
    phone = lead_info.get("phone")
    property_address = _extract_property_address(lead_info, email_body)
    requested_time = _extract_requested_datetime(email_body, calendar_service)
    booking_requested = _looks_like_booking_request(email_body) or requested_time is not None

    qa_agent = PropertyQAAgent(logger=LOGGER)
    qa_response = qa_agent.generate_qa_response(email_body, lead_info)

    response_parts = []
    if qa_response:
        response_parts.append("Let me answer your questions:\n\n" + qa_response)

    matcher = PropertyMatcher()
    objection = matcher.detect_objection(email_body)
    if objection:
        alternatives = matcher.find_alternatives(
            lead_budget=lead_info.get("budget_min") or lead_info.get("budget_max") or lead_info.get("budget"),
            current_location=lead_info.get("location_preference") or lead_info.get("location"),
            objection_type=objection["type"],
            bedrooms=lead_info.get("bedrooms"),
        )
        if alternatives:
            suggestion_text = matcher.generate_suggestion_email(
                lead_name=lead_name,
                objection=objection,
                alternatives=alternatives,
            )
            response_parts.append(_strip_wrapper(suggestion_text, lead_name))

    qualifier = LeadQualifier()
    score = qualifier.calculate_lead_score(lead_info)
    qual_status = qualifier.get_qualification_status(lead_info)
    if qualifier.should_ask_questions(score, qual_status):
        missing = qualifier.identify_missing_info(lead_info)
        questions = qualifier.generate_qualifying_questions(missing)
        if questions:
            response_parts.append(questions)

    if booking_requested:
        if not requested_time:
            response_parts.append(
                "I can help schedule your viewing right away, but I need an exact preferred date and time "
                "(for example, 'Saturday at 3:00 PM')."
            )
        elif calendar_service.check_availability(requested_time, duration_minutes=30):
            booking = calendar_service.create_booking(
                name=lead_name,
                email=lead_email,
                start_time=requested_time,
                property_address=property_address,
                phone=phone,
                notes="Property viewing request via email responder",
            )
            if booking.get("success"):
                booking_uid = booking.get("booking_uid", "")
                booking_link = (
                    f"https://cal.com/bookings/{booking_uid}" if booking_uid else "{booking_link}"
                )
                booking_text = format_booking_confirmation(
                    lead_name=lead_name,
                    property_address=property_address or "[Property Address]",
                    date=requested_time.strftime("%A, %B %d, %Y"),
                    time=requested_time.strftime("%I:%M %p"),
                    booking_link=booking_link,
                )
                response_parts.append(_strip_wrapper(booking_text, lead_name))
            else:
                response_parts.append(
                    "I checked availability, but we hit an issue while creating your booking. "
                    "Please reply and I will confirm your slot manually right away."
                )
        else:
            alternatives = calendar_service.get_available_slots(requested_time.date(), count=3)
            if alternatives:
                alternative_slots = [
                    {
                        "date": slot.strftime("%A, %B %d, %Y"),
                        "time": slot.strftime("%I:%M %p UTC"),
                        "booking_link": _build_slot_booking_link(slot),
                    }
                    for slot in alternatives[:3]
                ]
                alt_text = format_alternative_times(
                    lead_name=lead_name,
                    property_address=property_address or "[Property Address]",
                    requested_time=requested_time.strftime("%A, %B %d at %I:%M %p"),
                    alternatives=alternative_slots,
                )
                response_parts.append(_strip_wrapper(alt_text, lead_name))
            else:
                response_parts.append(
                    f"Unfortunately, {requested_time.strftime('%A, %B %d at %I:%M %p')} is not available right now. "
                    "Please share another preferred date/time and I will check immediately."
                )

    if response_parts:
        return format_general_response(
            lead_name=lead_name,
            message="\n\n".join(response_parts),
        )

    return format_general_response(
        lead_name=lead_name,
        message=(
            "Thanks for reaching out! I will review your inquiry and get back to you with details shortly."
        ),
    )
