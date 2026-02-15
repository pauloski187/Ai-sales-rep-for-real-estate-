from sqlalchemy import Column, Integer, String, Float, DateTime, Text, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from enum import Enum as PyEnum
from backend.database.connection import Base

def _default_ai_settings() -> dict:
    # Callable default avoids shared mutable defaults across rows.
    return {
        "response_style": "friendly",
        "include_photo": True,
        "include_social": True,
        "include_license": True,
        "response_timing": "immediate",
        "language": "en",
    }

def _default_notification_settings() -> dict:
    return {
        "hot_leads": True,
        "appointments": True,
        "all_inquiries": False,
        "ai_failures": True,
        "daily_summary": True,
        "daily_summary_time": "18:00",
    }

class LeadStatus(str, PyEnum):
    """Lead status categories."""
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"

from sqlalchemy import Enum as SqlEnum
def _enum_values(enum_cls):
    return [e.value for e in enum_cls]

class QualificationStatus(str, PyEnum):
    UNQUALIFIED = "unqualified"
    PARTIALLY_QUALIFIED = "partially_qualified"
    FULLY_QUALIFIED = "fully_qualified"

class FollowUpStage(str, PyEnum):
    NEW_INQUIRY = "new_inquiry"
    CONTACTED = "contacted"
    VIEWING_SCHEDULED = "viewing_scheduled"
    VIEWED = "viewed"
    NEGOTIATION = "negotiation"
    CLOSED_WON = "closed_won"
    CLOSED_LOST = "closed_lost"
    COLD = "cold"

class FollowUpType(str, PyEnum):
    NO_RESPONSE = "no_response"
    POST_VIEWING = "post_viewing"
    OBJECTION_HANDLING = "objection_handling"
    DECISION_PENDING = "decision_pending"
    MANUAL = "manual"

class FollowUpStatus(str, PyEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    CANCELLED = "cancelled"

class SourceChannelEnum(str, PyEnum):
    WEBSITE = "website"
    GMAIL = "gmail"
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"

class Lead(Base):
    """
    Lead model to store potential client information.
    """
    __tablename__ = "leads"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True, index=True)
    phone = Column(String(50), nullable=True)
    budget_min = Column(Integer, nullable=True)
    budget_max = Column(Integer, nullable=True)
    bedrooms = Column(Integer, nullable=True)
    bathrooms = Column(Float, nullable=True)

    # Stored as JSON strings
    preferred_neighborhoods = Column(Text, nullable=True)
    must_have_features = Column(Text, nullable=True)

    timeline = Column(String(100), nullable=True)
    status = Column(String(20), default=LeadStatus.COLD.value)
    qualification_score = Column(Integer, default=0)
    temperature = Column(
        SqlEnum(LeadStatus, native_enum=False, values_callable=_enum_values),
        default=LeadStatus.COLD.value,
        nullable=False,
    )
    qualification_status = Column(
        SqlEnum(QualificationStatus, native_enum=False, values_callable=_enum_values),
        default=QualificationStatus.UNQUALIFIED.value,
        nullable=False,
    )
    missing_info = Column(JSON, default=list, nullable=True)
    current_stage = Column(
        SqlEnum(FollowUpStage, native_enum=False, values_callable=_enum_values),
        default=FollowUpStage.NEW_INQUIRY.value,
        nullable=False,
    )
    stage_changed_at = Column(DateTime, default=datetime.utcnow)
    last_contact_at = Column(DateTime, default=datetime.utcnow)
    next_follow_up_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)

    # --- New fields for multi-channel/AI classification ---
    source_channel = Column(
        SqlEnum(SourceChannelEnum, native_enum=False, values_callable=_enum_values),
        nullable=True,
    )
    source_identifier = Column(String(255), nullable=True)  # e.g. sender email, phone, etc.
    is_real_estate_related = Column(Integer, default=0)  # 0=False, 1=True
    classification_notes = Column(Text, nullable=True)  # AI's reasoning

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    conversations = relationship("Conversation", back_populates="lead", cascade="all, delete-orphan")
    # Unified, per-message audit trail across email + chat.
    conversation_messages = relationship(
        "ConversationMessage",
        back_populates="lead",
        cascade="all, delete-orphan",
    )
    appointments = relationship("Appointment", back_populates="lead", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="lead", cascade="all, delete-orphan")
    ai_actions = relationship("AIAction", back_populates="lead", cascade="all, delete-orphan")

class Conversation(Base):
    """
    Conversation history linked to a lead and/or session.
    """
    __tablename__ = "conversations"
    
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(255), unique=True, index=True, nullable=False)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True)
    
    # Stored as a JSON string
    messages = Column(Text, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationship
    lead = relationship("Lead", back_populates="conversations")

class ConversationMessage(Base):
    """
    Unified per-message conversation log for all lead communications.

    NOTE: We keep the existing `conversations` table (session_id + JSON messages)
    for backwards compatibility with older chat/session flows. This new table
    stores each inbound/outbound message as its own row.
    """
    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)

    # Message details
    type = Column(String(50), nullable=False)  # email_inbound, email_outbound, chat
    channel = Column(String(50), nullable=False)  # gmail, website, sms
    direction = Column(String(20), nullable=False)  # inbound, outbound
    sender = Column(String(20), nullable=False)  # lead, ai, agent

    # Content
    subject = Column(Text, nullable=True)
    content = Column(Text, nullable=False)

    # Metadata (session_id, email_id, etc.)
    # Can't name the attribute `metadata` because SQLAlchemy reserves it.
    metadata_json = Column("metadata", JSON, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    lead = relationship("Lead", back_populates="conversation_messages")

class Appointment(Base):
    """
    Appointment model for property viewings or meetings.
    """
    __tablename__ = "appointments"
    
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    property_address = Column(String, nullable=False)
    scheduled_time = Column(DateTime, nullable=False)
    cal_booking_id = Column(String, nullable=False)
    status = Column(String, nullable=False)
    reminder_24h_sent = Column(Boolean, default=False)
    reminder_1h_sent = Column(Boolean, default=False)

    lead = relationship("Lead", back_populates="appointments")

class FollowUp(Base):
    """Scheduled follow-up messages tied to a lead lifecycle stage."""
    __tablename__ = "follow_ups"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False, index=True)
    stage = Column(
        SqlEnum(FollowUpStage, native_enum=False, values_callable=_enum_values),
        nullable=False,
    )
    follow_up_type = Column(
        SqlEnum(FollowUpType, native_enum=False, values_callable=_enum_values),
        nullable=False,
    )
    scheduled_at = Column(DateTime, nullable=False, index=True)
    sent_at = Column(DateTime, nullable=True)
    status = Column(
        SqlEnum(FollowUpStatus, native_enum=False, values_callable=_enum_values),
        default=FollowUpStatus.PENDING.value,
        nullable=False,
        index=True,
    )
    message_template = Column(String(100), nullable=False)
    metadata_json = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    lead = relationship("Lead", back_populates="follow_ups")


class AIAction(Base):
    """Tracks AI-generated actions for dashboard activity queues."""
    __tablename__ = "ai_actions"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=True, index=True)
    action_type = Column(String(50), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), default="scheduled", nullable=False, index=True)
    scheduled_time = Column(DateTime, nullable=True)
    completed_time = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="ai_actions")


class AgentProfile(Base):
    __tablename__ = "agent_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, unique=True, nullable=True)

    # Personal Info
    full_name = Column(String(255), default="")
    title = Column(String(255), default="Real Estate Agent")
    license_number = Column(String(100), nullable=True)
    agency_name = Column(String(255), nullable=True)
    photo_url = Column(Text, nullable=True)

    # Contact
    email = Column(String(255), nullable=True)
    phone = Column(String(50), nullable=True)
    office_phone = Column(String(50), nullable=True)
    whatsapp = Column(String(50), nullable=True)

    # Social
    linkedin_url = Column(Text, nullable=True)
    instagram_url = Column(Text, nullable=True)
    twitter_url = Column(Text, nullable=True)
    facebook_url = Column(Text, nullable=True)

    # Bio
    bio = Column(Text, nullable=True)

    # Settings (JSON)
    ai_settings = Column(JSON, default=_default_ai_settings)
    notification_settings = Column(JSON, default=_default_notification_settings)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
