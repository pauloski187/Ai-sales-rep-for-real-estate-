from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database import models
from backend.services.follow_up_service import FollowUpService

router = APIRouter()


class FollowUpCreateRequest(BaseModel):
    lead_id: int
    follow_up_type: str = models.FollowUpType.MANUAL.value
    days_delay: float = 0


class FollowUpResponse(BaseModel):
    id: int
    lead_id: int
    stage: str
    follow_up_type: str
    scheduled_at: datetime
    sent_at: Optional[datetime]
    status: str
    message_template: str
    metadata: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


@router.get("/follow-ups", response_model=List[FollowUpResponse])
def list_follow_ups(db: Session = Depends(get_db)):
    rows = db.query(models.FollowUp).order_by(models.FollowUp.scheduled_at.asc()).all()
    out: List[FollowUpResponse] = []
    for row in rows:
        out.append(
            FollowUpResponse(
                id=row.id,
                lead_id=row.lead_id,
                stage=row.stage,
                follow_up_type=row.follow_up_type,
                scheduled_at=row.scheduled_at,
                sent_at=row.sent_at,
                status=row.status,
                message_template=row.message_template,
                metadata=row.metadata_json,
            )
        )
    return out


@router.post("/follow-ups", response_model=FollowUpResponse)
def create_follow_up(payload: FollowUpCreateRequest, db: Session = Depends(get_db)):
    svc = FollowUpService(db=db)
    try:
        item = svc.create_follow_up(payload.lead_id, payload.follow_up_type, payload.days_delay)
        return FollowUpResponse(
            id=item.id,
            lead_id=item.lead_id,
            stage=item.stage,
            follow_up_type=item.follow_up_type,
            scheduled_at=item.scheduled_at,
            sent_at=item.sent_at,
            status=item.status,
            message_template=item.message_template,
            metadata=item.metadata_json,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/follow-ups/{follow_up_id}")
def cancel_follow_up(follow_up_id: int, db: Session = Depends(get_db)):
    item = db.query(models.FollowUp).filter(models.FollowUp.id == follow_up_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    item.status = models.FollowUpStatus.CANCELLED.value
    db.commit()
    return {"message": f"Follow-up {follow_up_id} cancelled"}


@router.post("/follow-ups/{follow_up_id}/send")
def send_follow_up_now(follow_up_id: int, db: Session = Depends(get_db)):
    svc = FollowUpService(db=db)
    ok = svc.send_follow_up(follow_up_id)
    if not ok:
        raise HTTPException(status_code=400, detail="Failed to send follow-up")
    return {"message": f"Follow-up {follow_up_id} sent"}
