import json
import logging
from datetime import datetime

from langchain_core.tools import tool

from backend.database import crud
from backend.database.connection import SessionLocal
from backend.rag.retriever import semantic_property_search
from backend.services.calendar_service import CalendarService
from backend.services.lead_service import LeadService

lead_service = LeadService()
calendar_service = CalendarService()
logger = logging.getLogger(__name__)


def _format_property_result(index: int, item: dict) -> str:
    address = item.get("address") or "Address unavailable"
    price = item.get("price")
    beds = item.get("beds")
    baths = item.get("baths")
    features = item.get("key_features") or item.get("features") or []

    price_text = f"${int(float(price)):,}" if price is not None else "N/A"
    beds_text = str(beds) if beds is not None else "N/A"
    baths_text = str(baths) if baths is not None else "N/A"
    features_text = ", ".join(str(feature).strip() for feature in features[:5] if str(feature).strip()) or "N/A"

    return (
        f"{index}. {address}\n"
        f"   - Price: {price_text}\n"
        f"   - Beds: {beds_text}\n"
        f"   - Baths: {baths_text}\n"
        f"   - Key features: {features_text}"
    )


@tool
def search_properties(
    query: str,
    max_results: int = 5,
    min_price: int | None = None,
    max_price: int | None = None,
    bedrooms: int | None = None,
    neighborhood: str | None = None,
) -> str:
    """Search listings from the property RAG store using semantic similarity and optional filters."""
    results = semantic_property_search(
        query,
        k=max_results,
        min_price=min_price,
        max_price=max_price,
        bedrooms=bedrooms,
        neighborhood=neighborhood,
    )
    if not results:
        response_text = "No matching properties found right now. Try broadening budget, location, or bedroom filters."
        logger.info("search_properties return: %s", response_text)
        return response_text

    lines = ["Matching properties:"]
    for i, item in enumerate(results, start=1):
        lines.append(_format_property_result(i, item))

    response_text = "\n".join(lines)
    logger.info("search_properties return: %s", response_text)
    return response_text


@tool
def save_lead(
    session_id: str,
    name: str | None = None,
    email: str | None = None,
    phone: str | None = None,
    budget_min: int | None = None,
    budget_max: int | None = None,
    timeline: str | None = None,
    pre_approved: bool | None = None,
    preferred_neighborhoods: list[str] | None = None,
) -> str:
    """Create or update a lead in the database from collected qualification details."""
    db = SessionLocal()
    try:
        payload = {
            "name": name,
            "email": email,
            "phone": phone,
            "budget_min": budget_min,
            "budget_max": budget_max,
            "timeline": timeline,
            "pre_approved": pre_approved,
            "preferred_neighborhoods": preferred_neighborhoods or [],
            "source": "website",
            "source_session_id": session_id,
        }
        score, temperature = lead_service.score_lead(payload)
        payload = lead_service.normalize_for_db(payload)
        payload["lead_score"] = score
        payload["temperature"] = temperature
        lead = crud.create_or_update_lead(db, payload)
        return f"Lead saved (id={lead.id}, score={lead.lead_score}, temperature={lead.temperature.value})."
    finally:
        db.close()


@tool
def book_appointment(
    session_id: str,
    name: str,
    email: str,
    property_address: str,
    when: str,
    phone: str | None = None,
    property_id: str | None = None,
) -> str:
    """Book a property showing in Cal.com and persist the appointment in the database."""
    db = SessionLocal()
    try:
        lead_payload = {
            "name": name,
            "email": email,
            "phone": phone,
            "source": "website",
            "source_session_id": session_id,
        }
        lead_score, temperature = lead_service.score_lead(lead_payload)
        lead_payload["lead_score"] = lead_score
        lead_payload["temperature"] = temperature
        lead = crud.create_or_update_lead(db, lead_payload)

        dt = calendar_service.parse_datetime(when)
        booking = calendar_service.create_booking(
            name=name,
            email=email,
            start_time=dt,
            property_address=property_address,
            phone=phone,
        )
        if not booking.get("success"):
            return f"Booking failed: {booking.get('error', 'unknown error')}"

        appointment = crud.create_appointment(
            db,
            lead_id=lead.id,
            property_address=property_address,
            scheduled_time=dt,
            property_id=property_id,
            cal_booking_id=booking.get("booking_id"),
        )
        return (
            f"Booked showing for {name} at {property_address} on {dt.isoformat()}. "
            f"appointment_id={appointment.id}, cal_booking_id={appointment.cal_booking_id}"
        )
    except Exception as exc:
        return f"Booking failed: {exc}"
    finally:
        db.close()


TOOLS = [search_properties, save_lead, book_appointment]
