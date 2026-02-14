from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from backend.database.connection import get_db
from backend.database import crud, models
from typing import List, Dict, Optional
from pydantic import BaseModel
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


class ConversationResponse(BaseModel):
    id: int
    session_id: str
    lead_id: Optional[int]
    messages: str  # JSON string
    created_at: datetime
    updated_at: datetime

    # Include lead info
    lead_name: Optional[str] = None
    lead_email: Optional[str] = None

    class Config:
        from_attributes = True


@router.get("/conversations", response_model=List[ConversationResponse])
def list_conversations(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)):
    """List conversations with pagination and lead details."""
    try:
        convs = db.query(models.Conversation).order_by(models.Conversation.updated_at.desc()).offset(skip).limit(limit).all()
        results = []
        for c in convs:
            lead = None
            if c.lead_id:
                lead = db.query(models.Lead).filter(models.Lead.id == c.lead_id).first()
            results.append(ConversationResponse(
                id=c.id,
                session_id=c.session_id,
                lead_id=c.lead_id,
                messages=c.messages or "[]",
                created_at=c.created_at,
                updated_at=c.updated_at,
                lead_name=getattr(lead, "name", None) if lead else None,
                lead_email=getattr(lead, "email", None) if lead else None,
            ))
        return results
    except Exception as e:
        logger.error(f"Error listing conversations: {e}")
        raise HTTPException(status_code=500, detail="Error listing conversations")


@router.get("/conversations/{session_id}", response_model=ConversationResponse)
def get_conversation(session_id: str, db: Session = Depends(get_db)):
    """Retrieve a single conversation by session_id including full message history and lead details."""
    try:
        conv = crud.get_conversation_by_session(db, session_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")

        lead = None
        if conv.lead_id:
            lead = db.query(models.Lead).filter(models.Lead.id == conv.lead_id).first()

        return ConversationResponse(
            id=conv.id,
            session_id=conv.session_id,
            lead_id=conv.lead_id,
            messages=conv.messages or "[]",
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            lead_name=getattr(lead, "name", None) if lead else None,
            lead_email=getattr(lead, "email", None) if lead else None,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error retrieving conversation {session_id}: {e}")
        raise HTTPException(status_code=500, detail="Error retrieving conversation")
