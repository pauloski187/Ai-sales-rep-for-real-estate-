from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.connection import get_db
from backend.schemas.lead import LeadResponse

router = APIRouter()


@router.get("/leads", response_model=list[LeadResponse])
def list_leads(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    rows = crud.get_leads(db, skip=skip, limit=limit)
    return [LeadResponse(**crud.serialize_lead(row)) for row in rows]


@router.get("/leads/{lead_id}", response_model=LeadResponse)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    row = crud.get_lead(db, lead_id)
    if not row:
        raise HTTPException(status_code=404, detail="Lead not found")
    return LeadResponse(**crud.serialize_lead(row))
