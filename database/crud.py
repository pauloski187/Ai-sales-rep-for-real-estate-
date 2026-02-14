from sqlalchemy.orm import Session
from backend.database.models import Lead, Conversation, Appointment
from datetime import datetime
from typing import Optional, List
import json
import logging

logger = logging.getLogger(__name__)

# --- Lead CRUD ---

def create_lead(db: Session, **kwargs) -> Lead:
    """Creates a new lead in the database."""
    try:
        new_lead = Lead(**kwargs)
        db.add(new_lead)
        db.commit()
        db.refresh(new_lead)
        logger.info(f"Lead created with ID: {new_lead.id}")
        return new_lead
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating lead: {e}")
        raise

def get_lead(db: Session, lead_id: int) -> Optional[Lead]:
    """Retrieves a lead by ID."""
    return db.query(Lead).filter(Lead.id == lead_id).first()

def get_lead_by_email(db: Session, email: str) -> Optional[Lead]:
    """Retrieves a lead by email address."""
    return db.query(Lead).filter(Lead.email == email).first()

def update_lead(db: Session, lead_id: int, **kwargs) -> Optional[Lead]:
    """Updates lead information."""
    db_lead = get_lead(db, lead_id)
    if not db_lead:
        return None
    
    try:
        for key, value in kwargs.items():
            if hasattr(db_lead, key):
                setattr(db_lead, key, value)
        
        db_lead.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(db_lead)
        return db_lead
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating lead {lead_id}: {e}")
        raise

def get_all_leads(db: Session, skip: int = 0, limit: int = 100, status_filter: Optional[str] = None) -> List[Lead]:
    """Retrieves a list of leads with filtering and pagination."""
    query = db.query(Lead)
    if status_filter:
        query = query.filter(Lead.status == status_filter)
    
    return query.order_by(Lead.created_at.desc()).offset(skip).limit(limit).all()

# --- Conversation CRUD ---

def create_conversation(db: Session, session_id: str, lead_id: Optional[int] = None) -> Conversation:
    """Creates a new conversation record."""
    try:
        new_conv = Conversation(
            session_id=session_id,
            lead_id=lead_id,
            messages=json.dumps([]) # Initialize as empty JSON array
        )
        db.add(new_conv)
        db.commit()
        db.refresh(new_conv)
        return new_conv
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating conversation: {e}")
        raise

def get_conversation_by_session(db: Session, session_id: str) -> Optional[Conversation]:
    """Retrieves a conversation by session ID."""
    return db.query(Conversation).filter(Conversation.session_id == session_id).first()

def update_conversation_messages(db: Session, session_id: str, messages: list) -> Optional[Conversation]:
    """Updates the message history of a conversation."""
    db_conv = get_conversation_by_session(db, session_id)
    if not db_conv:
        return None
    
    try:
        db_conv.messages = json.dumps(messages)
        db_conv.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(db_conv)
        return db_conv
    except Exception as e:
        db.rollback()
        logger.error(f"Error updating conversation {session_id}: {e}")
        raise

# --- Appointment CRUD ---

def create_appointment(db: Session, **kwargs) -> Appointment:
    """Creates a new appointment."""
    try:
        new_appointment = Appointment(**kwargs)
        db.add(new_appointment)
        db.commit()
        db.refresh(new_appointment)
        return new_appointment
    except Exception as e:
        db.rollback()
        logger.error(f"Error creating appointment: {e}")
        raise
