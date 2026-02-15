from datetime import datetime
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import models
from backend.database.connection import get_db

logger = logging.getLogger(__name__)
router = APIRouter()


class AppointmentResponse(BaseModel):
    """Frontend-ready appointment payload mapped from the current DB schema."""

    id: int
    lead_id: Optional[int]
    property_address: str
    scheduled_datetime: datetime
    scheduled_time: datetime
    duration_minutes: int
    status: str
    calendar_event_id: Optional[str]
    notes: Optional[str]
    created_at: datetime

    lead_name: Optional[str] = None
    lead_email: Optional[str] = None
    lead_phone: Optional[str] = None


@router.get("/appointments", response_model=List[AppointmentResponse])
def list_appointments(
    upcoming_only: bool = Query(False),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """List appointments with optional status and upcoming filters."""
    try:
        query = db.query(models.Appointment)
        now = datetime.utcnow()

        if upcoming_only:
            query = query.filter(models.Appointment.scheduled_time > now)
        if status:
            query = query.filter(models.Appointment.status == status)

        appointments = (
            query.order_by(models.Appointment.scheduled_time.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )

        results: List[AppointmentResponse] = []
        for appt in appointments:
            lead = None
            if appt.lead_id:
                lead = db.query(models.Lead).filter(models.Lead.id == appt.lead_id).first()

            results.append(
                AppointmentResponse(
                    id=appt.id,
                    lead_id=appt.lead_id,
                    property_address=appt.property_address,
                    scheduled_datetime=appt.scheduled_time,
                    scheduled_time=appt.scheduled_time,
                    duration_minutes=60,
                    status=appt.status,
                    calendar_event_id=getattr(appt, "cal_booking_id", None),
                    notes=None,
                    created_at=getattr(appt, "scheduled_time", datetime.utcnow()),
                    lead_name=getattr(lead, "name", None) if lead else None,
                    lead_email=getattr(lead, "email", None) if lead else None,
                    lead_phone=getattr(lead, "phone", None) if lead else None,
                )
            )

        return results
    except Exception as e:
        logger.exception("Error listing appointments, returning empty result: %s", e)
        # Graceful fallback keeps dashboard widgets functional even when
        # appointment schema/data is temporarily inconsistent.
        return []


@router.get("/appointments/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(appointment_id: int, db: Session = Depends(get_db)):
    """Return a single appointment including basic lead details."""
    try:
        appt = db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()
        if not appt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        lead = None
        if appt.lead_id:
            lead = db.query(models.Lead).filter(models.Lead.id == appt.lead_id).first()

        return AppointmentResponse(
            id=appt.id,
            lead_id=appt.lead_id,
            property_address=appt.property_address,
            scheduled_datetime=appt.scheduled_time,
            scheduled_time=appt.scheduled_time,
            duration_minutes=60,
            status=appt.status,
            calendar_event_id=getattr(appt, "cal_booking_id", None),
            notes=None,
            created_at=getattr(appt, "scheduled_time", datetime.utcnow()),
            lead_name=getattr(lead, "name", None) if lead else None,
            lead_email=getattr(lead, "email", None) if lead else None,
            lead_phone=getattr(lead, "phone", None) if lead else None,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving appointment {appointment_id}: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving appointment")


@router.patch("/appointments/{appointment_id}", response_model=AppointmentResponse)
def update_appointment(appointment_id: int, payload: dict, db: Session = Depends(get_db)):
    """Update appointment status for dashboard workflows."""
    try:
        appt = db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()
        if not appt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        if payload.get("status"):
            appt.status = payload["status"]

        db.commit()
        db.refresh(appt)

        lead = None
        if appt.lead_id:
            lead = db.query(models.Lead).filter(models.Lead.id == appt.lead_id).first()

        return AppointmentResponse(
            id=appt.id,
            lead_id=appt.lead_id,
            property_address=appt.property_address,
            scheduled_datetime=appt.scheduled_time,
            scheduled_time=appt.scheduled_time,
            duration_minutes=60,
            status=appt.status,
            calendar_event_id=getattr(appt, "cal_booking_id", None),
            notes=None,
            created_at=getattr(appt, "scheduled_time", datetime.utcnow()),
            lead_name=getattr(lead, "name", None) if lead else None,
            lead_email=getattr(lead, "email", None) if lead else None,
            lead_phone=getattr(lead, "phone", None) if lead else None,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating appointment {appointment_id}: {e}")
        raise HTTPException(status_code=500, detail="Error updating appointment")


@router.delete("/appointments/{appointment_id}")
def delete_appointment(appointment_id: int, db: Session = Depends(get_db)):
    """Soft-cancel an appointment by setting status to cancelled."""
    try:
        appt = db.query(models.Appointment).filter(models.Appointment.id == appointment_id).first()
        if not appt:
            raise HTTPException(status_code=404, detail="Appointment not found")

        appt.status = "cancelled"
        db.commit()
        return {"message": f"Appointment {appointment_id} cancelled"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error cancelling appointment {appointment_id}: {e}")
        raise HTTPException(status_code=500, detail="Error cancelling appointment")
