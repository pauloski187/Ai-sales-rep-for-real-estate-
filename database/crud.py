from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from backend.database.models import Lead, Conversation, ConversationMessage, Appointment, AgentProfile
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

# --- Unified ConversationMessage CRUD ---

def create_conversation_message(
    db: Session,
    *,
    lead_id: int,
    type: str,
    channel: str,
    direction: str,
    sender: str,
    content: str,
    subject: Optional[str] = None,
    metadata: Optional[dict] = None,
) -> ConversationMessage:
    """Create a single unified conversation message row."""
    try:
        conv = ConversationMessage(
            lead_id=lead_id,
            type=type,
            channel=channel,
            direction=direction,
            sender=sender,
            subject=subject,
            content=content,
            metadata_json=metadata,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv
    except Exception as e:
        db.rollback()
        logger.error("Error creating conversation message for lead_id=%s: %s", lead_id, e)
        raise


def get_conversation_messages_by_lead(db: Session, lead_id: int) -> List[ConversationMessage]:
    """Chronological thread for a lead."""
    return (
        db.query(ConversationMessage)
        .filter(ConversationMessage.lead_id == lead_id)
        .order_by(ConversationMessage.created_at.asc(), ConversationMessage.id.asc())
        .all()
    )


def get_latest_conversation_messages_per_lead(db: Session, limit: int = 100) -> List[ConversationMessage]:
    """Get the latest message row per lead (for a list view)."""
    subq = (
        db.query(
            ConversationMessage.lead_id.label("lead_id"),
            func.max(ConversationMessage.created_at).label("max_created_at"),
        )
        .group_by(ConversationMessage.lead_id)
        .subquery()
    )

    # Join on timestamp; if multiple rows share the same timestamp, tie-break by id in Python.
    rows = (
        db.query(ConversationMessage)
        .join(
            subq,
            and_(
                ConversationMessage.lead_id == subq.c.lead_id,
                ConversationMessage.created_at == subq.c.max_created_at,
            ),
        )
        .order_by(ConversationMessage.created_at.desc())
        .limit(limit)
        .all()
    )
    # If multiple rows share the same timestamp for a lead, pick the highest id.
    best_by_lead: dict[int, ConversationMessage] = {}
    for r in rows:
        existing = best_by_lead.get(int(r.lead_id))
        if existing is None or (r.created_at, r.id) > (existing.created_at, existing.id):
            best_by_lead[int(r.lead_id)] = r

    deduped = list(best_by_lead.values())
    deduped.sort(key=lambda r: (r.created_at, r.id), reverse=True)
    return deduped


def get_lead_by_source_identifier(
    db: Session,
    *,
    source_channel: str,
    source_identifier: str,
) -> Optional[Lead]:
    """Lookup helper for chat sessions (source_identifier is often session_id)."""
    return (
        db.query(Lead)
        .filter(Lead.source_channel == source_channel, Lead.source_identifier == source_identifier)
        .first()
    )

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

# --- Agent Profile CRUD ---

def get_agent_profile(db: Session) -> AgentProfile:
    """Get agent profile, create a default row if none exists."""
    profile = db.query(AgentProfile).first()
    if profile:
        return profile

    try:
        profile = AgentProfile(full_name="Agent", title="Real Estate Agent")
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        logger.error("Error creating default agent profile: %s", e)
        raise


def update_agent_profile(db: Session, updates: dict) -> AgentProfile:
    """Update agent profile with provided fields."""
    profile = get_agent_profile(db)
    try:
        for field, value in (updates or {}).items():
            if value is None:
                continue
            if hasattr(profile, field):
                setattr(profile, field, value)

        profile.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        logger.error("Error updating agent profile: %s", e)
        raise


def update_profile_photo(db: Session, photo_url: str) -> AgentProfile:
    """Update profile photo URL."""
    profile = get_agent_profile(db)
    try:
        profile.photo_url = photo_url
        profile.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        logger.error("Error updating profile photo: %s", e)
        raise


def update_ai_settings(db: Session, settings: dict) -> AgentProfile:
    """Merge-update AI settings."""
    profile = get_agent_profile(db)
    try:
        current = profile.ai_settings or {}
        profile.ai_settings = {**current, **(settings or {})}
        profile.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        logger.error("Error updating AI settings: %s", e)
        raise


def update_notification_settings(db: Session, settings: dict) -> AgentProfile:
    """Merge-update notification settings."""
    profile = get_agent_profile(db)
    try:
        current = profile.notification_settings or {}
        profile.notification_settings = {**current, **(settings or {})}
        profile.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(profile)
        return profile
    except Exception as e:
        db.rollback()
        logger.error("Error updating notification settings: %s", e)
        raise
