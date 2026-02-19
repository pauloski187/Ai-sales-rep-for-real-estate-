import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.connection import get_db
from backend.database import models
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
    try:
        if demo_only:
            demo_source_column = getattr(models.Lead, "source_identifier", None)
            query = db.query(models.Lead)
            if demo_source_column is not None:
                query = query.filter(demo_source_column.like("demo_usa_dayinlife_%"))
            rows = query.order_by(models.Lead.created_at.desc()).offset(skip).limit(limit).all()
        else:
            rows = crud.get_leads(db, skip=skip, limit=limit)
    except SQLAlchemyError as exc:
        logger.exception("Leads query failed: %s", exc)
        try:
            db.rollback()
        except Exception:
            pass
        try:
            fallback_rows = crud.get_leads_schema_safe(db, skip=skip, limit=limit, demo_only=demo_only)
            return [LeadResponse(**item) for item in fallback_rows]
        except Exception as fallback_exc:
            logger.exception("Leads fallback query failed: %s", fallback_exc)
            return []
    except Exception as exc:
        logger.exception("Unexpected leads error: %s", exc)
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
