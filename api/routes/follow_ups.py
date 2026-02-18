from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import resend
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database import crud, models
from backend.services.follow_up_service import FollowUpService
from backend.services.email_signature import generate_email_signature

router = APIRouter()
logger = logging.getLogger(__name__)
DEFAULT_DEMO_TAG = "demo_usa_dayinlife_2026w07"
DEFAULT_FOLLOW_UP_TYPE = "manual"

try:
    DEFAULT_FOLLOW_UP_TYPE = models.FollowUpType.MANUAL.value
except Exception:
    # Keep router importable even when follow-up enums are not present yet.
    pass


def _demo_only_enabled() -> bool:
    return os.getenv("DEMO_ONLY_MODE", "false").strip().lower() in {"1", "true", "yes"}


def _demo_tag() -> str:
    return (os.getenv("DEMO_DATA_TAG") or DEFAULT_DEMO_TAG).strip()


def _is_demo_lead(lead: Optional[models.Lead]) -> bool:
    if not lead:
        return False
    if not _demo_only_enabled():
        return True
    source_identifier = getattr(lead, "source_identifier", "") or ""
    return source_identifier.startswith(f"{_demo_tag()}:")


def _rollback_if_needed(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        pass


class FollowUpCreateRequest(BaseModel):
    lead_id: int
    follow_up_type: str = DEFAULT_FOLLOW_UP_TYPE
    days_delay: float = 0


class FollowUpResponse(BaseModel):
    id: int
    lead_id: int
    lead_name: Optional[str] = None
    lead_email: Optional[str] = None
    lead_phone: Optional[str] = None
    lead_temperature: Optional[str] = None
    follow_up_type: str
    stage: str
    scheduled_at: datetime
    status: str
    original_inquiry: Optional[str] = None
    days_overdue: Optional[int] = None
    suggested_message: Optional[str] = None

    class Config:
        from_attributes = True


class SnoozeRequest(BaseModel):
    days: int


def _to_follow_up_response(item: models.FollowUp, now: datetime) -> FollowUpResponse:
    lead = item.lead
    days_overdue = None
    if item.scheduled_at < now and item.status == models.FollowUpStatus.PENDING.value:
        days_overdue = (now - item.scheduled_at).days

    return FollowUpResponse(
        id=item.id,
        lead_id=item.lead_id,
        lead_name=getattr(lead, "name", None) if lead else None,
        lead_email=getattr(lead, "email", None) if lead else None,
        lead_phone=getattr(lead, "phone", None) if lead else None,
        lead_temperature=(
            str(getattr(lead, "temperature", "")) if lead and getattr(lead, "temperature", None) is not None else None
        ),
        follow_up_type=item.follow_up_type,
        stage=item.stage,
        scheduled_at=item.scheduled_at,
        status=item.status,
        original_inquiry=((lead.notes or "")[:200] if lead and getattr(lead, "notes", None) else None),
        days_overdue=days_overdue,
        suggested_message=(crud.generate_follow_up_message(item, lead) if lead else None),
    )


@router.get("/follow-ups", response_model=List[FollowUpResponse])
def get_follow_ups_list(
    status: str = "pending",
    overdue: bool = False,
    due_today: bool = False,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """Get list of follow-ups with filtering."""
    try:
        rows = crud.get_follow_ups(
            db,
            status=status,
            overdue_only=overdue,
            due_today_only=due_today,
            limit=limit,
        )
        now = datetime.utcnow()
        if _demo_only_enabled():
            rows = [item for item in rows if _is_demo_lead(getattr(item, "lead", None))]
        return [_to_follow_up_response(item, now) for item in rows]
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error fetching follow-ups (returning empty list): %s", e, exc_info=True)
        return []


@router.get("/follow-ups/stats")
def get_stats(db: Session = Depends(get_db)):
    """Get follow-up statistics for dashboard widget."""
    try:
        stats = crud.get_follow_up_stats(db)
        if not _demo_only_enabled():
            return stats

        # Recompute lightweight demo-only stats to avoid mixed-data widgets.
        rows = crud.get_follow_ups(db, status="pending", overdue_only=False, due_today_only=False, limit=1000)
        rows = [item for item in rows if _is_demo_lead(getattr(item, "lead", None))]
        now = datetime.utcnow()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today_end = today_start + timedelta(days=1)
        week_end = today_start + timedelta(days=7)

        overdue = sum(1 for item in rows if item.scheduled_at < now and item.status == models.FollowUpStatus.PENDING.value)
        due_today = sum(
            1
            for item in rows
            if item.status == models.FollowUpStatus.PENDING.value
            and item.scheduled_at >= today_start
            and item.scheduled_at < today_end
        )
        upcoming = sum(
            1
            for item in rows
            if item.status == models.FollowUpStatus.PENDING.value
            and item.scheduled_at >= today_end
            and item.scheduled_at < week_end
        )
        total_pending = sum(1 for item in rows if item.status == models.FollowUpStatus.PENDING.value)
        return {
            "overdue": overdue,
            "due_today": due_today,
            "upcoming": upcoming,
            "total_pending": total_pending,
        }
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error fetching follow-up stats (returning zeros): %s", e, exc_info=True)
        return {"overdue": 0, "due_today": 0, "upcoming": 0, "total_pending": 0}


@router.post("/follow-ups/{follow_up_id}/send")
def send_follow_up_now(follow_up_id: int, db: Session = Depends(get_db)):
    """Manually send a follow-up email immediately via Resend."""
    follow_up = crud.get_follow_up_by_id(db, follow_up_id)
    if not follow_up:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    lead = follow_up.lead
    if not lead or not lead.email:
        raise HTTPException(status_code=400, detail="Lead has no email")

    profile = crud.get_agent_profile(db)
    message = crud.generate_follow_up_message(follow_up, lead, profile)
    signature = generate_email_signature(profile)
    html = f"<html><body><p>{message.replace(chr(10), '<br>')}</p>{signature}</body></html>"

    try:
        api_key = (os.getenv("RESEND_API_KEY") or "").strip()
        if not api_key:
            raise HTTPException(status_code=500, detail="RESEND_API_KEY is not configured")
        resend.api_key = api_key

        from_email = (profile.email or os.getenv("RESEND_FROM_EMAIL") or "onboarding@resend.dev").strip()
        from_name = (profile.full_name or "RealtyFlow AI").strip()
        response = resend.Emails.send(
            {
                "from": f"{from_name} <{from_email}>",
                "to": [lead.email],
                "subject": "Following up on your property inquiry",
                "html": html,
            }
        )

        updated = crud.mark_follow_up_complete(db, follow_up_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to update follow-up status after send")

        logger.info("Sent follow-up id=%s lead_id=%s", follow_up_id, lead.id)
        return {
            "success": True,
            "message": "Follow-up sent successfully",
            "resend_id": response.get("id") if isinstance(response, dict) else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error sending follow-up id=%s: %s", follow_up_id, e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/follow-ups/{follow_up_id}/complete")
def mark_complete(follow_up_id: int, db: Session = Depends(get_db)):
    """Mark follow-up as completed without sending."""
    try:
        follow_up = crud.mark_follow_up_complete(db, follow_up_id)
        if not follow_up:
            raise HTTPException(status_code=404, detail="Follow-up not found")
        logger.info("Marked follow-up %s as complete", follow_up_id)
        return {"success": True, "message": "Follow-up marked as complete"}
    except HTTPException:
        raise
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error marking follow-up complete: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/follow-ups/{follow_up_id}/snooze")
def snooze(follow_up_id: int, request: SnoozeRequest, db: Session = Depends(get_db)):
    """Snooze follow-up by X days."""
    try:
        if request.days <= 0:
            raise HTTPException(status_code=400, detail="days must be greater than 0")
        follow_up = crud.snooze_follow_up(db, follow_up_id, request.days)
        if not follow_up:
            raise HTTPException(status_code=404, detail="Follow-up not found")
        logger.info("Snoozed follow-up %s by %s days", follow_up_id, request.days)
        return {
            "success": True,
            "message": f"Follow-up snoozed by {request.days} days",
            "new_scheduled_at": follow_up.scheduled_at.isoformat(),
        }
    except HTTPException:
        raise
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error snoozing follow-up: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# Backward-compatible create/cancel endpoints retained.
@router.post("/follow-ups", response_model=FollowUpResponse)
def create_follow_up(payload: FollowUpCreateRequest, db: Session = Depends(get_db)):
    svc = FollowUpService(db=db)
    try:
        item = svc.create_follow_up(payload.lead_id, payload.follow_up_type, payload.days_delay)
        return _to_follow_up_response(item, datetime.utcnow())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/follow-ups/{follow_up_id}")
def cancel_follow_up(follow_up_id: int, db: Session = Depends(get_db)):
    item = crud.get_follow_up_by_id(db, follow_up_id)
    if not item:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    item.status = models.FollowUpStatus.CANCELLED.value
    db.commit()
    return {"message": f"Follow-up {follow_up_id} cancelled"}
