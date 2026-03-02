from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
import logging
from datetime import datetime

from backend.api.demo_filters import apply_lead_demo_filter, demo_tag
from backend.database import crud
from backend.database.connection import get_db
from backend.database.models import Appointment, Lead
from backend.schemas.appointment import AppointmentCreate, AppointmentResponse

router = APIRouter()
logger = logging.getLogger(__name__)


def _list_appointments_raw_fallback(db: Session, *, skip: int, limit: int, demo_only: bool) -> list[AppointmentResponse]:
    inspector = inspect(db.bind)
    table_names = set(inspector.get_table_names())
    if "appointments" not in table_names:
        return []

    appt_cols = {col["name"] for col in inspector.get_columns("appointments")}
    lead_cols = {col["name"] for col in inspector.get_columns("leads")} if "leads" in table_names else set()

    if "lead_id" not in appt_cols:
        return []

    time_col = next((c for c in ("scheduled_time", "scheduled_datetime", "appointment_time", "start_time") if c in appt_cols), None)
    if not time_col:
        return []
    address_col = next((c for c in ("property_address", "address", "location", "title") if c in appt_cols), None)
    if not address_col:
        return []

    created_col = "created_at" if "created_at" in appt_cols else time_col
    status_col = "status" if "status" in appt_cols else None
    property_id_col = "property_id" if "property_id" in appt_cols else None
    booking_col = next((c for c in ("cal_booking_id", "booking_id", "calendar_event_id") if c in appt_cols), None)

    where_sql = ""
    params: dict[str, object] = {"limit": limit, "skip": skip}
    if demo_only and "source_identifier" in lead_cols:
        where_sql = 'WHERE l."source_identifier" LIKE :demo_prefix'
        params["demo_prefix"] = f"{demo_tag()}:%"

    stmt = text(
        f"""
        SELECT
            a."id" AS id,
            a."lead_id" AS lead_id,
            l."name" AS lead_name,
            a."{address_col}" AS property_address,
            a."{time_col}" AS scheduled_time,
            {"a." + '"' + property_id_col + '"' if property_id_col else "NULL"} AS property_id,
            {"a." + '"' + booking_col + '"' if booking_col else "NULL"} AS cal_booking_id,
            {("a." + '"' + status_col + '"') if status_col else "'scheduled'"} AS status,
            a."{created_col}" AS created_at
        FROM "appointments" a
        JOIN "leads" l ON l."id" = a."lead_id"
        {where_sql}
        ORDER BY a."{time_col}" ASC
        LIMIT :limit OFFSET :skip
        """
    )
    rows = db.execute(stmt, params).mappings().all()
    out: list[AppointmentResponse] = []
    for row in rows:
        out.append(
            AppointmentResponse(
                id=int(row["id"]),
                lead_id=int(row["lead_id"]),
                lead_name=row.get("lead_name"),
                property_address=str(row.get("property_address") or "Property Viewing"),
                scheduled_time=row.get("scheduled_time") or datetime.utcnow(),
                property_id=row.get("property_id"),
                cal_booking_id=row.get("cal_booking_id"),
                status=str(row.get("status") or "scheduled"),
                created_at=row.get("created_at") or row.get("scheduled_time") or datetime.utcnow(),
            )
        )
    return out


@router.get("/appointments", response_model=list[AppointmentResponse])
def list_appointments(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    demo_only: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    try:
        query = db.query(Appointment)
        query = query.join(Lead, Appointment.lead_id == Lead.id)
        query = apply_lead_demo_filter(query, Lead, demo_only)
        rows = query.order_by(Appointment.scheduled_time.asc()).offset(skip).limit(limit).all()
    except Exception as exc:
        logger.exception("Appointments ORM query failed, using raw fallback: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        try:
            return _list_appointments_raw_fallback(db, skip=skip, limit=limit, demo_only=demo_only)
        except Exception as fallback_exc:
            logger.exception("Appointments raw fallback failed: %s", fallback_exc)
            return []

    out: list[AppointmentResponse] = []
    for row in rows:
        try:
            out.append(
                AppointmentResponse(
                    id=row.id,
                    lead_id=row.lead_id,
                    lead_name=row.lead.name if getattr(row, "lead", None) else None,
                    property_address=row.property_address or "Property Viewing",
                    scheduled_time=row.scheduled_time or datetime.utcnow(),
                    property_id=row.property_id,
                    cal_booking_id=row.cal_booking_id,
                    status=row.status.value if hasattr(row.status, "value") else str(row.status or "scheduled"),
                    created_at=row.created_at or row.scheduled_time or datetime.utcnow(),
                )
            )
        except Exception as exc:
            logger.warning("Skipping invalid appointment id=%s due to serialization error: %s", getattr(row, "id", None), exc)
    return out


@router.post("/appointments", response_model=AppointmentResponse)
def create_appointment(payload: AppointmentCreate, db: Session = Depends(get_db)):
    lead = crud.get_lead(db, payload.lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    row = crud.create_appointment(
        db,
        lead_id=payload.lead_id,
        property_address=payload.property_address,
        scheduled_time=payload.scheduled_time,
        property_id=payload.property_id,
    )

    return AppointmentResponse(
        id=row.id,
        lead_id=row.lead_id,
        lead_name=row.lead.name if getattr(row, "lead", None) else None,
        property_address=row.property_address,
        scheduled_time=row.scheduled_time,
        property_id=row.property_id,
        cal_booking_id=row.cal_booking_id,
        status=row.status.value if hasattr(row.status, "value") else str(row.status),
        created_at=row.created_at,
    )
