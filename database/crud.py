import json
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.database.models import Appointment, AppointmentStatus, Conversation, Lead, LeadTemperature


def create_or_update_lead(db: Session, payload: dict) -> Lead:
    lead = None
    email = payload.get("email")
    session_id = payload.get("source_session_id")

    if email:
        lead = db.query(Lead).filter(Lead.email == email).first()
    if lead is None and session_id:
        lead = db.query(Lead).filter(Lead.source_session_id == session_id).first()

    if lead is None:
        lead = Lead(**payload)
        db.add(lead)
    else:
        for key, value in payload.items():
            if value is not None and hasattr(lead, key):
                setattr(lead, key, value)

    db.commit()
    db.refresh(lead)
    return lead


def get_lead(db: Session, lead_id: int) -> Lead | None:
    return db.query(Lead).filter(Lead.id == lead_id).first()


def get_leads(db: Session, skip: int = 0, limit: int = 100) -> list[Lead]:
    return db.query(Lead).order_by(Lead.created_at.desc()).offset(skip).limit(limit).all()


def create_conversation_message(db: Session, session_id: str, role: str, message: str, lead_id: int | None = None) -> Conversation:
    row = Conversation(session_id=session_id, role=role, message=message, lead_id=lead_id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def get_session_conversation(db: Session, session_id: str, limit: int = 50) -> list[Conversation]:
    return (
        db.query(Conversation)
        .filter(Conversation.session_id == session_id)
        .order_by(Conversation.created_at.asc(), Conversation.id.asc())
        .limit(limit)
        .all()
    )


def create_appointment(
    db: Session,
    *,
    lead_id: int,
    property_address: str,
    scheduled_time: datetime,
    property_id: str | None = None,
    cal_booking_id: str | None = None,
    status: AppointmentStatus = AppointmentStatus.SCHEDULED,
) -> Appointment:
    item = Appointment(
        lead_id=lead_id,
        property_address=property_address,
        scheduled_time=scheduled_time,
        property_id=property_id,
        cal_booking_id=cal_booking_id,
        status=status,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_appointments(db: Session, skip: int = 0, limit: int = 100) -> list[Appointment]:
    return db.query(Appointment).order_by(Appointment.scheduled_time.asc()).offset(skip).limit(limit).all()


def get_appointment(db: Session, appointment_id: int) -> Appointment | None:
    return db.query(Appointment).filter(Appointment.id == appointment_id).first()


def lead_stats(db: Session) -> dict:
    total = db.query(func.count(Lead.id)).scalar() or 0
    hot = db.query(func.count(Lead.id)).filter(Lead.temperature == LeadTemperature.HOT).scalar() or 0
    warm = db.query(func.count(Lead.id)).filter(Lead.temperature == LeadTemperature.WARM).scalar() or 0
    cold = db.query(func.count(Lead.id)).filter(Lead.temperature == LeadTemperature.COLD).scalar() or 0
    booked = db.query(func.count(Appointment.id)).filter(Appointment.status == AppointmentStatus.SCHEDULED).scalar() or 0
    return {"total_leads": total, "hot": hot, "warm": warm, "cold": cold, "scheduled_appointments": booked}


def serialize_lead(lead: Lead) -> dict:
    neighborhoods = []
    if lead.preferred_neighborhoods:
        try:
            neighborhoods = json.loads(lead.preferred_neighborhoods)
        except Exception:
            neighborhoods = [lead.preferred_neighborhoods]

    return {
        "id": lead.id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "budget_min": lead.budget_min,
        "budget_max": lead.budget_max,
        "timeline": lead.timeline,
        "pre_approved": lead.pre_approved,
        "preferred_neighborhoods": neighborhoods,
        "lead_score": lead.lead_score,
        "temperature": lead.temperature.value if isinstance(lead.temperature, LeadTemperature) else str(lead.temperature),
        "source": lead.source,
        "source_session_id": lead.source_session_id,
        "created_at": lead.created_at,
        "updated_at": lead.updated_at,
    }
