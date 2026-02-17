from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.database.connection import get_db
from backend.database import crud
from backend.database import models as db_models
from backend.database.models import LeadStatus
from pydantic import BaseModel
from typing import Optional, List
import logging
import os
from datetime import datetime

logger = logging.getLogger(__name__)
router = APIRouter()
DEFAULT_DEMO_TAG = "demo_usa_dayinlife_2026w07"


def _demo_only_enabled() -> bool:
    return os.getenv("DEMO_ONLY_MODE", "true").strip().lower() in {"1", "true", "yes"}


def _demo_tag() -> str:
    return (os.getenv("DEMO_DATA_TAG") or DEFAULT_DEMO_TAG).strip()


def _demo_like_pattern() -> str:
    return f"{_demo_tag()}:%"


def _apply_demo_filter(query):
    if not _demo_only_enabled():
        return query
    return query.filter(crud.Lead.source_identifier.like(_demo_like_pattern()))


def _is_demo_lead(lead: crud.Lead) -> bool:
    if not _demo_only_enabled():
        return True
    source_identifier = getattr(lead, "source_identifier", "") or ""
    return source_identifier.startswith(f"{_demo_tag()}:")


def _rollback_if_needed(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        pass


class LeadResponse(BaseModel):
    """Response model for lead data."""
    id: int
    name: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    budget_min: Optional[int]
    budget_max: Optional[int]
    bedrooms: Optional[int]
    bathrooms: Optional[float]
    preferred_neighborhoods: Optional[str]
    must_have_features: Optional[str]
    timeline: Optional[str]
    status: str
    temperature: Optional[str] = None
    qualification_status: Optional[str] = None
    current_stage: Optional[str] = None
    stage_changed_at: Optional[datetime] = None
    last_contact_at: Optional[datetime] = None
    # Frontend "Source" column compatibility
    source: Optional[str] = None
    source_identifier: Optional[str] = None
    notes: Optional[str]

    class Config:
        from_attributes = True


def _to_lead_response(lead: crud.Lead) -> LeadResponse:
    # Map DB fields to frontend-friendly names.
    source_channel = getattr(lead, "source_channel", None)
    source_identifier = getattr(lead, "source_identifier", None)
    return LeadResponse(
        id=lead.id,
        name=getattr(lead, "name", None),
        email=getattr(lead, "email", None),
        phone=getattr(lead, "phone", None),
        budget_min=getattr(lead, "budget_min", None),
        budget_max=getattr(lead, "budget_max", None),
        bedrooms=getattr(lead, "bedrooms", None),
        bathrooms=getattr(lead, "bathrooms", None),
        preferred_neighborhoods=getattr(lead, "preferred_neighborhoods", None),
        must_have_features=getattr(lead, "must_have_features", None),
        timeline=getattr(lead, "timeline", None),
        status=str(getattr(lead, "status", "")),
        temperature=getattr(lead, "temperature", None),
        qualification_status=getattr(lead, "qualification_status", None),
        current_stage=getattr(lead, "current_stage", None),
        stage_changed_at=getattr(lead, "stage_changed_at", None),
        last_contact_at=getattr(lead, "last_contact_at", None),
        source=str(source_channel) if source_channel is not None else None,
        source_identifier=source_identifier,
        notes=getattr(lead, "notes", None),
    )


def _safe_parse_float(value):
    try:
        return float(value) if value is not None else None
    except Exception:
        return None


def _safe_parse_int(value):
    try:
        return int(value) if value is not None else None
    except Exception:
        return None


def _fallback_fetch_leads(db: Session, status: Optional[str], skip: int, limit: int):
    where_clauses = []
    params = {"skip": skip, "limit": limit}
    if status:
        where_clauses.append("status = :status")
        params["status"] = status
    if _demo_only_enabled():
        where_clauses.append("source_identifier LIKE :demo_like")
        params["demo_like"] = _demo_like_pattern()

    where_clause = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    rows = db.execute(
        text(
            f"""
            SELECT
                id, name, email, phone, budget_min, budget_max, bedrooms, bathrooms,
                preferred_neighborhoods, must_have_features, timeline, status,
                temperature::text AS temperature,
                qualification_status::text AS qualification_status,
                current_stage::text AS current_stage,
                stage_changed_at, last_contact_at, source_channel::text AS source_channel,
                source_identifier, notes, created_at
            FROM leads
            {where_clause}
            ORDER BY created_at DESC
            OFFSET :skip LIMIT :limit
            """
        ),
        params,
    ).mappings().all()

    out = []
    for r in rows:
        out.append(
            LeadResponse(
                id=_safe_parse_int(r.get("id")) or 0,
                name=r.get("name"),
                email=r.get("email"),
                phone=r.get("phone"),
                budget_min=_safe_parse_int(r.get("budget_min")),
                budget_max=_safe_parse_int(r.get("budget_max")),
                bedrooms=_safe_parse_int(r.get("bedrooms")),
                bathrooms=_safe_parse_float(r.get("bathrooms")),
                preferred_neighborhoods=r.get("preferred_neighborhoods"),
                must_have_features=r.get("must_have_features"),
                timeline=r.get("timeline"),
                status=str(r.get("status") or ""),
                temperature=str(r.get("temperature")) if r.get("temperature") is not None else None,
                qualification_status=(
                    str(r.get("qualification_status"))
                    if r.get("qualification_status") is not None
                    else None
                ),
                current_stage=str(r.get("current_stage")) if r.get("current_stage") is not None else None,
                stage_changed_at=r.get("stage_changed_at"),
                last_contact_at=r.get("last_contact_at"),
                source=str(r.get("source_channel")) if r.get("source_channel") is not None else None,
                source_identifier=r.get("source_identifier"),
                notes=r.get("notes"),
            )
        )
    return out


class LeadUpdateRequest(BaseModel):
    """Request model for updating a lead."""
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    budget_min: Optional[int] = None
    budget_max: Optional[int] = None
    bedrooms: Optional[int] = None
    bathrooms: Optional[float] = None
    preferred_neighborhoods: Optional[str] = None
    must_have_features: Optional[str] = None
    timeline: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None


@router.get("/leads", response_model=List[LeadResponse])
def get_all_leads(
    db: Session = Depends(get_db),
    status: Optional[str] = Query(None, description="Filter by lead status (hot, warm, cold)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
):
    """
    Retrieve all leads with optional filtering by status.
    
    **Query Parameters:**
    - `status`: Filter by lead status (hot, warm, cold)
    - `skip`: Number of records to skip (default: 0)
    - `limit`: Number of records to return (default: 100, max: 1000)
    
    **Returns:** List of leads
    """
    try:
        if status:
            leads = (
                _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == status))
                .offset(skip)
                .limit(limit)
                .all()
            )
        else:
            leads = (
                _apply_demo_filter(db.query(crud.Lead))
                .order_by(crud.Lead.created_at.desc())
                .offset(skip)
                .limit(limit)
                .all()
            )
        return [_to_lead_response(lead) for lead in leads]
    except Exception as e:
        logger.error(f"Error retrieving leads via ORM; using SQL fallback: {e}")
        _rollback_if_needed(db)
        try:
            return _fallback_fetch_leads(db, status=status, skip=skip, limit=limit)
        except Exception as fallback_err:
            logger.error(f"Error retrieving leads: {fallback_err}")
            raise HTTPException(status_code=500, detail="Error retrieving leads")


@router.get("/leads/{lead_id:int}", response_model=LeadResponse)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    """
    Retrieve a specific lead by ID.
    
    **Path Parameters:**
    - `lead_id`: The ID of the lead
    
    **Returns:** Lead details or 404 if not found
    """
    try:
        lead = crud.get_lead(db, lead_id)
        if not lead or not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Lead not found")
        return _to_lead_response(lead)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving lead {lead_id}: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving lead")


@router.patch("/leads/{lead_id:int}", response_model=LeadResponse)
def update_lead(
    lead_id: int,
    lead_update: LeadUpdateRequest,
    db: Session = Depends(get_db)
):
    """
    Update a lead's information.
    
    **Path Parameters:**
    - `lead_id`: The ID of the lead to update
    
    **Request Body:** LeadUpdateRequest with fields to update (all optional)
    
    **Returns:** Updated lead details or 404 if not found
    """
    try:
        lead = crud.get_lead(db, lead_id)
        if not lead or not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Lead not found")
        
        update_data = lead_update.dict(exclude_unset=True)
        updated_lead = crud.update_lead(db, lead_id, **update_data)
        return updated_lead
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating lead {lead_id}: {e}")
        raise HTTPException(status_code=500, detail="Error updating lead")


@router.delete("/leads/{lead_id:int}")
def delete_lead(lead_id: int, db: Session = Depends(get_db)):
    """
    Delete a lead by ID.
    
    **Path Parameters:**
    - `lead_id`: The ID of the lead to delete
    
    **Returns:** Success message or 404 if not found
    """
    try:
        lead = crud.get_lead(db, lead_id)
        if not lead or not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Lead not found")
        
        db.delete(lead)
        db.commit()
        return {"message": f"Lead {lead_id} deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting lead {lead_id}: {e}")
        raise HTTPException(status_code=500, detail="Error deleting lead")


@router.get("/leads/status/hot")
def get_hot_leads(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=1000)):
    """
    Get all leads with 'hot' status (ready to convert).
    """
    try:
        leads = (
            _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == "hot"))
            .order_by(crud.Lead.updated_at.desc())
            .limit(limit)
            .all()
        )
        return [_to_lead_response(lead) for lead in leads]
    except Exception as e:
        logger.error(f"Error retrieving hot leads: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving leads")


@router.get("/leads/status/warm")
def get_warm_leads(db: Session = Depends(get_db), limit: int = Query(50, ge=1, le=1000)):
    """
    Get all leads with 'warm' status (potential converters).
    """
    try:
        leads = (
            _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == "warm"))
            .order_by(crud.Lead.updated_at.desc())
            .limit(limit)
            .all()
        )
        return [_to_lead_response(lead) for lead in leads]
    except Exception as e:
        logger.error(f"Error retrieving warm leads: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving leads")


@router.get("/leads/stats")
def leads_stats(db: Session = Depends(get_db)):
    """Quick stats for leads: total, by status, new today."""
    try:
        now = __import__('datetime').datetime.utcnow()
        today_midnight = __import__('datetime').datetime(now.year, now.month, now.day)

        # Simple direct counts using the Lead model exposed in crud
        total_leads = _apply_demo_filter(db.query(crud.Lead)).count()
        hot = _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == 'hot')).count()
        warm = _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == 'warm')).count()
        cold = _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.status == 'cold')).count()
        new_today = _apply_demo_filter(db.query(crud.Lead).filter(crud.Lead.created_at >= today_midnight)).count()

        return {
            "total": total_leads,
            "by_status": {"hot": hot, "warm": warm, "cold": cold},
            "new_today": new_today,
        }
    except Exception as e:
        logger.error(f"Error computing leads stats: {e}")
        raise HTTPException(status_code=500, detail="Error computing leads stats")


@router.get("/leads/recent")
def recent_leads(db: Session = Depends(get_db), limit: int = Query(10, ge=1, le=100)):
    """Return recent leads with a short conversation preview if available."""
    try:
        leads = _apply_demo_filter(db.query(crud.Lead)).order_by(crud.Lead.created_at.desc()).limit(limit).all()
        # Attach a small conversation preview if conversation exists
        results = []
        for lead in leads:
            preview = None
            # find latest conversation for this lead
            conv = db.query(db_models.Conversation).filter(db_models.Conversation.lead_id == lead.id).order_by(db_models.Conversation.updated_at.desc()).first()
            if conv and conv.messages:
                try:
                    msgs = __import__('json').loads(conv.messages)
                    if isinstance(msgs, list) and msgs:
                        preview = (msgs[-1].get('content') if isinstance(msgs[-1], dict) else str(msgs[-1]))[:200]
                except Exception:
                    preview = None

            lr = _to_lead_response(lead)
            lr_dict = lr.dict()
            lr_dict["conversation_preview"] = preview
            results.append(lr_dict)
        return results
    except Exception as e:
        logger.error(f"Error retrieving recent leads via ORM; using SQL fallback: {e}")
        _rollback_if_needed(db)
        try:
            rows = _fallback_fetch_leads(db, status=None, skip=0, limit=limit)
            results = []
            for lr in rows:
                item = lr.dict()
                item["conversation_preview"] = None
                results.append(item)
            return results
        except Exception as fallback_err:
            logger.error(f"Error retrieving recent leads: {fallback_err}")
            raise HTTPException(status_code=500, detail="Error retrieving recent leads")


@router.patch("/leads/{lead_id:int}/status")
def update_lead_status(lead_id: int, payload: dict, db: Session = Depends(get_db)):
    """Update only the status of a lead."""
    try:
        status = payload.get('status')
        if status not in ('hot', 'warm', 'cold'):
            raise HTTPException(status_code=400, detail="Invalid status value")
        lead = crud.get_lead(db, lead_id)
        if not lead or not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Lead not found")
        updated = crud.update_lead(db, lead_id, status=status)
        return _to_lead_response(updated)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating lead status for {lead_id}: {e}")
        raise HTTPException(status_code=500, detail="Error updating lead status")


@router.post("/leads/{lead_id:int}/notes")
def add_lead_notes(lead_id: int, payload: dict, db: Session = Depends(get_db)):
    """Append notes to a lead with a timestamp."""
    try:
        notes = payload.get('notes')
        if not isinstance(notes, str) or not notes.strip():
            raise HTTPException(status_code=400, detail="Notes must be a non-empty string")

        lead = crud.get_lead(db, lead_id)
        if not lead or not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Lead not found")

        timestamp = __import__('datetime').datetime.utcnow().isoformat()
        new_entry = f"[{timestamp}] {notes.strip()}\n"
        updated_notes = (lead.notes or "") + new_entry
        updated = crud.update_lead(db, lead_id, notes=updated_notes)
        return _to_lead_response(updated)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding notes to lead {lead_id}: {e}")
        raise HTTPException(status_code=500, detail="Error adding notes to lead")
