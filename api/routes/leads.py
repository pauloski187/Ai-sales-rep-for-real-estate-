import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.connection import get_db
from backend.database.models import Lead
from backend.schemas.lead import LeadResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/leads", response_model=list[LeadResponse])
def list_leads(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    demo_only: bool = Query(default=True),
    db: Session = Depends(get_db),
):
    total_leads = db.query(Lead).count()
    first_three = [lead.name for lead in db.query(Lead).limit(3).all()]
    logger.info(f"Total leads in DB: {total_leads}")
    logger.info(f"First 3 leads: {first_three}")

    try:
        rows = crud.get_leads(db, skip=skip, limit=limit)
    except SQLAlchemyError as exc:
        logger.exception("Leads query failed: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        return []

    out: list[LeadResponse] = []
    for row in rows:
        try:
            out.append(LeadResponse(**crud.serialize_lead(row)))
        except Exception as exc:
            logger.warning("Skipping invalid lead id=%s due to serialization error: %s", getattr(row, "id", None), exc)
    return out


@router.get("/leads/{lead_id}", response_model=LeadResponse)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    row = crud.get_lead(db, lead_id)
    if not row:
        raise HTTPException(status_code=404, detail="Lead not found")
    try:
        return LeadResponse(**crud.serialize_lead(row))
    except Exception as exc:
        logger.error("Lead %s failed serialization: %s", lead_id, exc)
        raise HTTPException(status_code=500, detail="Lead data is invalid")
