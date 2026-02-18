from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.connection import get_db

router = APIRouter()


@router.get("/admin/stats")
def get_admin_stats(db: Session = Depends(get_db)):
    return crud.lead_stats(db)
