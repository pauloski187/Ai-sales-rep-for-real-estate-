from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
import logging
from datetime import datetime

from backend.api.demo_filters import apply_lead_demo_filter
from backend.database import crud
from backend.database.connection import get_db
from backend.database.models import Appointment, Lead
from backend.schemas.appointment import AppointmentCreate, AppointmentResponse

router = APIRouter()
logger = logging.getLogger(__name__)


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
    except SQLAlchemyError as exc:
        logger.exception("Appointments query failed: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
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
