import json
from datetime import datetime, timedelta

from sqlalchemy import func, inspect, text
from sqlalchemy.orm import Session

from backend.database.models import (
    AgentProfile,
    Appointment,
    AppointmentStatus,
    Conversation,
    FollowUp,
    FollowUpStatus,
    Lead,
    LeadTemperature,
)


def _json_loads_dict(raw: object, fallback: dict) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return dict(fallback)


def _json_dumps(data: dict) -> str:
    return json.dumps(data)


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


def get_leads_schema_safe(
    db: Session,
    *,
    skip: int = 0,
    limit: int = 100,
    demo_only: bool = True,
) -> list[dict]:
    """
    Fallback path for deployments where ORM models and DB schema drift apart.
    Builds a tolerant SELECT using only columns that exist in the live DB.
    """
    engine = db.get_bind()
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if "leads" not in table_names:
        return []

    columns = {col["name"] for col in inspector.get_columns("leads")}

    def col_or_default(column: str, default_sql: str) -> str:
        return f'"{column}"' if column in columns else default_sql

    where_sql = ""
    params = {"limit": limit, "skip": skip}
    if demo_only and "source_identifier" in columns:
        where_sql = 'WHERE "source_identifier" LIKE :demo_pattern'
        params["demo_pattern"] = "demo_usa_dayinlife_%"

    order_expr = '"created_at" DESC' if "created_at" in columns else '"id" DESC'
    stmt = text(
        f"""
        SELECT
            "id",
            {col_or_default("name", "NULL")} AS "name",
            {col_or_default("email", "NULL")} AS "email",
            {col_or_default("phone", "NULL")} AS "phone",
            {col_or_default("budget_min", "NULL")} AS "budget_min",
            {col_or_default("budget_max", "NULL")} AS "budget_max",
            {col_or_default("timeline", "NULL")} AS "timeline",
            {col_or_default("pre_approved", "NULL")} AS "pre_approved",
            {col_or_default("preferred_neighborhoods", "NULL")} AS "preferred_neighborhoods",
            {col_or_default("lead_score", "0")} AS "lead_score",
            {col_or_default("temperature", "'cold'")} AS "temperature",
            {col_or_default("status", "NULL")} AS "status",
            {col_or_default("source", "'website'")} AS "source",
            {col_or_default("source_session_id", "NULL")} AS "source_session_id",
            {col_or_default("created_at", "CURRENT_TIMESTAMP")} AS "created_at",
            {col_or_default("updated_at", "CURRENT_TIMESTAMP")} AS "updated_at"
        FROM "leads"
        {where_sql}
        ORDER BY {order_expr}
        LIMIT :limit
        OFFSET :skip
        """
    )

    rows = db.execute(stmt, params).mappings().all()
    output: list[dict] = []
    for row in rows:
        raw_neighborhoods = row.get("preferred_neighborhoods")
        neighborhoods: list[str] = []
        if raw_neighborhoods:
            try:
                parsed = json.loads(raw_neighborhoods)
                neighborhoods = parsed if isinstance(parsed, list) else [str(raw_neighborhoods)]
            except Exception:
                neighborhoods = [str(raw_neighborhoods)]

        output.append(
            {
                "id": int(row["id"]),
                "name": row.get("name"),
                "email": row.get("email"),
                "phone": row.get("phone"),
                "budget_min": row.get("budget_min"),
                "budget_max": row.get("budget_max"),
                "timeline": row.get("timeline"),
                "pre_approved": row.get("pre_approved"),
                "preferred_neighborhoods": neighborhoods,
                "lead_score": int(row.get("lead_score") or 0),
                "temperature": str(row.get("temperature") or "cold"),
                "status": row.get("status") or str(row.get("temperature") or "cold"),
                "source": str(row.get("source") or "website"),
                "source_session_id": row.get("source_session_id"),
                "created_at": row.get("created_at") or datetime.utcnow(),
                "updated_at": row.get("updated_at") or row.get("created_at") or datetime.utcnow(),
            }
        )
    return output


def create_conversation_message(db: Session, session_id: str, role: str, message: str, lead_id: int | None = None) -> Conversation:
    payload = [{"role": role, "content": message, "timestamp": datetime.utcnow().isoformat()}]
    row = Conversation(session_id=session_id, messages=json.dumps(payload), lead_id=lead_id)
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
    status_value = status.value if hasattr(status, "value") else str(status)
    if status_value.lower() == "scheduled":
        status_value = "SCHEDULED"
    item = Appointment(
        lead_id=lead_id,
        property_address=property_address,
        scheduled_time=scheduled_time,
        property_id=property_id,
        cal_booking_id=cal_booking_id,
        status=status_value,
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
    booked = (
        db.query(func.count(Appointment.id))
        .filter((Appointment.status == "SCHEDULED") | (Appointment.status == AppointmentStatus.SCHEDULED))
        .scalar()
        or 0
    )
    return {"total_leads": total, "hot": hot, "warm": warm, "cold": cold, "scheduled_appointments": booked}


def serialize_lead(lead: Lead) -> dict:
    neighborhoods = []
    raw_neighborhoods = getattr(lead, "preferred_neighborhoods", None)
    if raw_neighborhoods:
        try:
            neighborhoods = json.loads(raw_neighborhoods)
        except Exception:
            neighborhoods = [raw_neighborhoods]

    raw_temperature = getattr(lead, "temperature", None)
    temp_value = raw_temperature.value if hasattr(raw_temperature, "value") else str(raw_temperature or "cold")

    return {
        "id": lead.id,
        "name": lead.name,
        "email": lead.email,
        "phone": lead.phone,
        "budget_min": lead.budget_min,
        "budget_max": lead.budget_max,
        "bedrooms": getattr(lead, "bedrooms", None),
        "timeline": lead.timeline,
        "pre_approved": getattr(lead, "pre_approved", None),
        "preferred_neighborhoods": neighborhoods,
        "must_have_features": getattr(lead, "must_have_features", None),
        "qualification_status": getattr(lead, "qualification_status", None),
        "current_stage": getattr(lead, "current_stage", None),
        "notes": getattr(lead, "notes", None),
        "stage_changed_at": getattr(lead, "stage_changed_at", None),
        "last_contact_at": getattr(lead, "last_contact_at", None),
        "lead_score": int(getattr(lead, "lead_score", 0) or 0),
        "temperature": temp_value,
        "status": getattr(lead, "status", None) or temp_value,
        "source": lead.source or "website",
        "source_session_id": lead.source_session_id,
        "created_at": lead.created_at or datetime.utcnow(),
        "updated_at": lead.updated_at or lead.created_at or datetime.utcnow(),
    }


def get_agent_profile(db: Session) -> AgentProfile:
    profile = db.query(AgentProfile).first()
    if profile is None:
        profile = AgentProfile(
            full_name="RealtyFlow AI Agent",
            title="Real Estate Agent",
            ai_settings=_json_dumps({
                "response_style": "friendly",
                "include_photo": True,
                "include_social": True,
                "include_license": True,
                "response_timing": "immediate",
                "language": "en",
            }),
            notification_settings=_json_dumps({
                "hot_leads": True,
                "appointments": True,
                "all_inquiries": False,
                "ai_failures": True,
                "daily_summary": True,
                "daily_summary_time": "18:00",
            }),
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def update_agent_profile(db: Session, updates: dict) -> AgentProfile:
    profile = get_agent_profile(db)
    for key, value in updates.items():
        if hasattr(profile, key):
            setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


def update_profile_photo(db: Session, photo_url: str) -> AgentProfile:
    profile = get_agent_profile(db)
    profile.photo_url = photo_url
    db.commit()
    db.refresh(profile)
    return profile


def update_ai_settings(db: Session, settings: dict) -> AgentProfile:
    profile = get_agent_profile(db)
    current = _json_loads_dict(
        profile.ai_settings,
        {
            "response_style": "friendly",
            "include_photo": True,
            "include_social": True,
            "include_license": True,
            "response_timing": "immediate",
            "language": "en",
        },
    )
    current.update(settings)
    profile.ai_settings = _json_dumps(current)
    db.commit()
    db.refresh(profile)
    return profile


def update_notification_settings(db: Session, settings: dict) -> AgentProfile:
    profile = get_agent_profile(db)
    current = _json_loads_dict(
        profile.notification_settings,
        {
            "hot_leads": True,
            "appointments": True,
            "all_inquiries": False,
            "ai_failures": True,
            "daily_summary": True,
            "daily_summary_time": "18:00",
        },
    )
    current.update(settings)
    profile.notification_settings = _json_dumps(current)
    db.commit()
    db.refresh(profile)
    return profile


def get_follow_ups(
    db: Session,
    *,
    status: str = "pending",
    overdue_only: bool = False,
    due_today_only: bool = False,
    limit: int = 100,
) -> list[FollowUp]:
    now = datetime.utcnow()
    query = db.query(FollowUp).order_by(FollowUp.scheduled_at.asc())
    if status:
        query = query.filter(FollowUp.status == status)
    if overdue_only:
        query = query.filter(FollowUp.scheduled_at < now)
    if due_today_only:
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)
        query = query.filter(FollowUp.scheduled_at >= today_start).filter(FollowUp.scheduled_at < today_end)
    return query.limit(limit).all()


def get_follow_up_stats(db: Session) -> dict:
    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)
    week_end = today_start + timedelta(days=7)

    pending = db.query(FollowUp).filter(FollowUp.status == FollowUpStatus.PENDING.value)

    overdue = pending.filter(FollowUp.scheduled_at < now).count()
    due_today = pending.filter(FollowUp.scheduled_at >= today_start).filter(FollowUp.scheduled_at < today_end).count()
    upcoming = pending.filter(FollowUp.scheduled_at >= today_end).filter(FollowUp.scheduled_at < week_end).count()
    total_pending = pending.count()
    return {
        "overdue": overdue,
        "due_today": due_today,
        "upcoming": upcoming,
        "total_pending": total_pending,
    }


def get_follow_up_by_id(db: Session, follow_up_id: int) -> FollowUp | None:
    return db.query(FollowUp).filter(FollowUp.id == follow_up_id).first()


def mark_follow_up_complete(db: Session, follow_up_id: int) -> FollowUp | None:
    row = get_follow_up_by_id(db, follow_up_id)
    if not row:
        return None
    row.status = FollowUpStatus.COMPLETED.value
    row.sent_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


def snooze_follow_up(db: Session, follow_up_id: int, days: int) -> FollowUp | None:
    row = get_follow_up_by_id(db, follow_up_id)
    if not row:
        return None
    row.scheduled_at = row.scheduled_at + timedelta(days=days)
    db.commit()
    db.refresh(row)
    return row


def generate_follow_up_message(item: FollowUp, lead: Lead | None, profile: AgentProfile | None = None) -> str:
    name = (lead.name or "there") if lead else "there"
    sender = (profile.full_name or "RealtyFlow AI") if profile else "RealtyFlow AI"
    return (
        f"Hi {name},\n\n"
        "Just checking in on your property inquiry. "
        "Let me know if you want to book a showing or have any questions.\n\n"
        f"Best,\n{sender}"
    )
