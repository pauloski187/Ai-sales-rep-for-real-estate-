from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database import crud, models

logger = logging.getLogger(__name__)
router = APIRouter()
DEFAULT_DEMO_TAG = "demo_usa_dayinlife_2026w07"


def _demo_only_enabled() -> bool:
    return os.getenv("DEMO_ONLY_MODE", "false").strip().lower() in {"1", "true", "yes"}


def _demo_tag() -> str:
    return (os.getenv("DEMO_DATA_TAG") or DEFAULT_DEMO_TAG).strip()


def _is_demo_lead(lead: Optional[models.Lead]) -> bool:
    if not lead:
        return False
    if not _demo_only_enabled():
        return True
    source_identifier = getattr(lead, "source_identifier", "") or ""
    return source_identifier.startswith(f"{_demo_tag()}:")


def _rollback_if_needed(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        pass


# -------------------------
# Unified, per-lead threads
# -------------------------

class LeadInfo(BaseModel):
    id: int
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    temperature: Optional[str] = None
    budget_min: Optional[int] = None
    budget_max: Optional[int] = None
    bedrooms: Optional[int] = None
    timeline: Optional[str] = None
    status: Optional[str] = None


class ConversationListItem(BaseModel):
    lead_id: int
    lead_name: Optional[str] = None
    lead_email: Optional[str] = None
    lead_phone: Optional[str] = None
    lead_temperature: Optional[str] = None
    last_message: str
    last_message_time: str
    last_channel: str
    last_type: str


class ConversationMessageItem(BaseModel):
    id: int
    lead_id: int
    type: str
    channel: str
    direction: str
    sender: str
    subject: Optional[str] = None
    content: str
    metadata: Optional[Dict[str, Any]] = None
    timestamp: str


class ConversationThreadResponse(BaseModel):
    lead: LeadInfo
    messages: List[ConversationMessageItem]


@router.get("/conversations", response_model=List[ConversationListItem])
def get_conversations_list(
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """List latest message per lead (unified across email + chat)."""
    try:
        latest = crud.get_latest_conversation_messages_per_lead(db, limit=limit)
        result: List[ConversationListItem] = []

        for conv in latest:
            lead = crud.get_lead(db, conv.lead_id) if conv.lead_id else None
            if not lead or not _is_demo_lead(lead):
                # If the lead was deleted but messages remain (shouldn't happen with cascade),
                # skip to keep the list stable.
                continue

            content = conv.content or ""
            last_message = (content[:100] + "...") if len(content) > 100 else content

            result.append(
                ConversationListItem(
                    lead_id=lead.id,
                    lead_name=getattr(lead, "name", None),
                    lead_email=getattr(lead, "email", None),
                    lead_phone=getattr(lead, "phone", None),
                    lead_temperature=str(getattr(lead, "temperature", "")) if getattr(lead, "temperature", None) is not None else None,
                    last_message=last_message,
                    last_message_time=conv.created_at.isoformat(),
                    last_channel=conv.channel,
                    last_type=conv.type,
                )
            )

        return result
    except Exception as e:
        logger.warning("Unified conversation_messages unavailable, falling back to legacy table: %s", e)
        _rollback_if_needed(db)
        try:
            convs = (
                db.query(models.Conversation)
                .order_by(models.Conversation.updated_at.desc())
                .limit(limit)
                .all()
            )
            result: List[ConversationListItem] = []
            for c in convs:
                if not c.lead_id:
                    continue
                lead = crud.get_lead(db, c.lead_id)
                if not lead or not _is_demo_lead(lead):
                    continue

                last_message = ""
                last_type = "chat"
                try:
                    msgs = json.loads(c.messages or "[]")
                    if isinstance(msgs, list) and msgs:
                        msg = msgs[-1]
                        if isinstance(msg, dict):
                            last_message = str(msg.get("content") or "")
                            last_type = str(msg.get("type") or "chat")
                        else:
                            last_message = str(msg)
                except Exception:
                    last_message = (c.messages or "")[:100]

                if len(last_message) > 100:
                    last_message = last_message[:100] + "..."

                result.append(
                    ConversationListItem(
                        lead_id=lead.id,
                        lead_name=getattr(lead, "name", None),
                        lead_email=getattr(lead, "email", None),
                        lead_phone=getattr(lead, "phone", None),
                        lead_temperature=(
                            str(getattr(lead, "temperature", ""))
                            if getattr(lead, "temperature", None) is not None
                            else None
                        ),
                        last_message=last_message,
                        last_message_time=c.updated_at.isoformat(),
                        last_channel="website",
                        last_type=last_type,
                    )
                )
            return result
        except Exception as fallback_err:
            logger.error("Error listing conversations via legacy fallback: %s", fallback_err, exc_info=True)
            return []


@router.get("/conversations/{lead_id}", response_model=ConversationThreadResponse)
def get_conversation_thread(lead_id: int, db: Session = Depends(get_db)):
    """Full unified conversation thread for a lead, ordered chronologically."""
    lead = crud.get_lead(db, lead_id)
    if not lead or not _is_demo_lead(lead):
        raise HTTPException(status_code=404, detail="Lead not found")

    try:
        rows = crud.get_conversation_messages_by_lead(db, lead_id)
        messages: List[ConversationMessageItem] = []
        for conv in rows:
            messages.append(
                ConversationMessageItem(
                    id=conv.id,
                    lead_id=conv.lead_id,
                    type=conv.type,
                    channel=conv.channel,
                    direction=conv.direction,
                    sender=conv.sender,
                    subject=conv.subject,
                    content=conv.content,
                    metadata=getattr(conv, "metadata_json", None),
                    timestamp=conv.created_at.isoformat(),
                )
            )

        lead_info = LeadInfo(
            id=lead.id,
            name=getattr(lead, "name", None),
            email=getattr(lead, "email", None),
            phone=getattr(lead, "phone", None),
            temperature=str(getattr(lead, "temperature", "")) if getattr(lead, "temperature", None) is not None else None,
            budget_min=getattr(lead, "budget_min", None),
            budget_max=getattr(lead, "budget_max", None),
            bedrooms=getattr(lead, "bedrooms", None),
            timeline=getattr(lead, "timeline", None),
            status=str(getattr(lead, "status", "")) if getattr(lead, "status", None) is not None else None,
        )
        return ConversationThreadResponse(lead=lead_info, messages=messages)
    except HTTPException:
        raise
    except Exception as e:
        logger.warning("Unified conversation thread unavailable for lead_id=%s, trying legacy fallback: %s", lead_id, e)
        _rollback_if_needed(db)
        try:
            conv = (
                db.query(models.Conversation)
                .filter(models.Conversation.lead_id == lead_id)
                .order_by(models.Conversation.updated_at.desc())
                .first()
            )
            messages: List[ConversationMessageItem] = []
            if conv and conv.messages:
                raw_msgs = json.loads(conv.messages or "[]")
                if isinstance(raw_msgs, list):
                    for idx, msg in enumerate(raw_msgs, start=1):
                        content = msg.get("content") if isinstance(msg, dict) else str(msg)
                        role = msg.get("role") if isinstance(msg, dict) else "unknown"
                        ts = msg.get("timestamp") if isinstance(msg, dict) else None
                        messages.append(
                            ConversationMessageItem(
                                id=idx,
                                lead_id=lead_id,
                                type="chat",
                                channel="website",
                                direction="inbound" if role in {"user", "lead"} else "outbound",
                                sender="lead" if role in {"user", "lead"} else "ai",
                                subject=None,
                                content=str(content or ""),
                                metadata=None,
                                timestamp=str(ts or conv.updated_at.isoformat()),
                            )
                        )

            lead_info = LeadInfo(
                id=lead.id,
                name=getattr(lead, "name", None),
                email=getattr(lead, "email", None),
                phone=getattr(lead, "phone", None),
                temperature=str(getattr(lead, "temperature", "")) if getattr(lead, "temperature", None) is not None else None,
                budget_min=getattr(lead, "budget_min", None),
                budget_max=getattr(lead, "budget_max", None),
                bedrooms=getattr(lead, "bedrooms", None),
                timeline=getattr(lead, "timeline", None),
                status=str(getattr(lead, "status", "")) if getattr(lead, "status", None) is not None else None,
            )
            return ConversationThreadResponse(lead=lead_info, messages=messages)
        except Exception as fallback_err:
            logger.error(
                "Error retrieving conversation for lead_id=%s via fallback: %s",
                lead_id,
                fallback_err,
                exc_info=True,
            )
            return ConversationThreadResponse(
                lead=LeadInfo(id=lead.id, name=getattr(lead, "name", None), email=getattr(lead, "email", None)),
                messages=[],
            )


# -------------------------------------
# Legacy chat session conversation APIs
# -------------------------------------

class ChatSessionConversationResponse(BaseModel):
    id: int
    session_id: str
    lead_id: Optional[int] = None
    messages: str  # JSON string
    created_at: datetime
    updated_at: datetime
    lead_name: Optional[str] = None
    lead_email: Optional[str] = None

    class Config:
        from_attributes = True


@router.get("/chat-sessions", response_model=List[ChatSessionConversationResponse])
def list_chat_sessions(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """Legacy: list session-based chat conversations (JSON transcript)."""
    try:
        convs = (
            db.query(models.Conversation)
            .order_by(models.Conversation.updated_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )
        results: List[ChatSessionConversationResponse] = []
        for c in convs:
            lead = crud.get_lead(db, c.lead_id) if c.lead_id else None
            if _demo_only_enabled() and not _is_demo_lead(lead):
                continue
            results.append(
                ChatSessionConversationResponse(
                    id=c.id,
                    session_id=c.session_id,
                    lead_id=c.lead_id,
                    messages=c.messages or "[]",
                    created_at=c.created_at,
                    updated_at=c.updated_at,
                    lead_name=getattr(lead, "name", None) if lead else None,
                    lead_email=getattr(lead, "email", None) if lead else None,
                )
            )
        return results
    except Exception as e:
        _rollback_if_needed(db)
        logger.error("Error listing chat sessions: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Error listing chat sessions")


@router.get("/chat-sessions/{session_id}", response_model=ChatSessionConversationResponse)
def get_chat_session(session_id: str, db: Session = Depends(get_db)):
    """Legacy: retrieve a session-based chat conversation (JSON transcript)."""
    try:
        conv = crud.get_conversation_by_session(db, session_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Chat session not found")

        lead = crud.get_lead(db, conv.lead_id) if conv.lead_id else None
        if _demo_only_enabled() and not _is_demo_lead(lead):
            raise HTTPException(status_code=404, detail="Chat session not found")
        return ChatSessionConversationResponse(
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
        _rollback_if_needed(db)
        logger.error("Error retrieving chat session %s: %s", session_id, e, exc_info=True)
        raise HTTPException(status_code=500, detail="Error retrieving chat session")
