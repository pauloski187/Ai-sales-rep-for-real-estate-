from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy.orm import Session
# Attempt to import LangChain components. If they are unavailable or fail
# to import (heavy C extensions like torch may fail), we provide lightweight
# fallbacks so the FastAPI app can start and the lead-capture flow can be
# exercised independently of full RAG/agent functionality.
try:
    from langchain_groq import ChatGroq
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
    from langgraph.prebuilt import create_react_agent
    from langchain_core.prompts import PromptTemplate
    _LANGCHAIN_AVAILABLE = True
except Exception:
    # Define lightweight fallbacks
    HumanMessage = None
    AIMessage = None
    SystemMessage = None
    ChatGroq = None
    create_react_agent = None
    PromptTemplate = None
    _LANGCHAIN_AVAILABLE = False


class SimpleChatMemory:
    """A tiny in-memory chat buffer used when LangChain memory is unavailable.

    - `chat_memory.messages` is a list of dicts: {"role": "user"|"assistant", "content": str}
    - provides `add_user_message` and `add_ai_message` methods on `chat_memory` for compatibility
    """
    def __init__(self):
        # Expose `chat_memory` object that has `.messages` and add_* methods
        self.chat_memory = self
        self.messages: List[Dict] = []

    def add_user_message(self, text: str):
        self.messages.append({"role": "user", "content": text})

    def add_ai_message(self, text: str):
        self.messages.append({"role": "assistant", "content": text})
from backend.config import get_settings
from backend.agents.tools import property_search_tool, booking_tool
from backend.database.connection import get_db
from backend.database.connection import SessionLocal
from backend.database import crud
from backend.database.models import SourceChannelEnum, FollowUpStage
from backend.services.lead_service import LeadExtractor
from typing import Dict, List, Optional
import json
import logging
from datetime import datetime
import asyncio
import os

# Set up logging
logger = logging.getLogger(__name__)

router = APIRouter()

# Initialize Lead Extractor (reusable across requests)
lead_extractor = LeadExtractor()

def _fallback_chat_reply(user_message: str) -> str:
    # Keep this short and professional; used when LLM/agent is unavailable or times out.
    msg = (user_message or "").strip()
    if msg:
        return (
            "Thanks for reaching out. I can help with listings and scheduling viewings.\n\n"
            "To help quickly, please share:\n"
            "- Location/neighborhood\n"
            "- Budget range\n"
            "- Bedrooms/bathrooms\n"
            "- Any must-have features\n\n"
            "If you want to book a viewing, tell me the property address plus your name, email, preferred date, and time."
        )
    return (
        "How can I help today? Share your preferred location, budget, and number of bedrooms, "
        "and I’ll suggest options and help schedule a viewing."
    )


def _extract_and_persist_lead(session_id: str, messages_for_extraction: List[Dict]):
    """
    Background worker to extract lead information and persist it to the DB.

    This uses its own DB session (`SessionLocal`) because the request-scoped
    `get_db` session will be closed when the request completes. Running this
    in the background ensures the chat response isn't delayed by DB/LLM work.

    All errors are caught and logged so they never affect the user response.
    """
    db = SessionLocal()
    try:
        # Extract structured data from conversation
        extracted_data = lead_extractor.extract_lead_info(messages_for_extraction)

        # Proceed only if there's meaningful extracted data
        if not extracted_data or not any(v is not None for v in extracted_data.values()):
            return

        # Score the lead
        lead_status = lead_extractor.score_lead(extracted_data)

        # Try to locate an existing lead (prefer email if available)
        lead = None
        if extracted_data.get("email"):
            lead = crud.get_lead_by_email(db, extracted_data["email"])

        # If no lead by email, try to find via conversation linkage
        if not lead:
            db_conv = crud.get_conversation_by_session(db, session_id)
            if db_conv and db_conv.lead_id:
                lead = crud.get_lead(db, db_conv.lead_id)

        # Prepare data for create/update (only non-null values)
        if lead:
            update_data = {k: v for k, v in extracted_data.items() if v is not None}
            update_data["status"] = lead_status
            update_data["source_channel"] = SourceChannelEnum.WEBSITE
            update_data["source_identifier"] = session_id
            update_data["is_real_estate_related"] = True

            # Convert list fields to JSON strings for DB storage
            if "preferred_neighborhoods" in update_data and update_data["preferred_neighborhoods"]:
                update_data["preferred_neighborhoods"] = json.dumps(update_data["preferred_neighborhoods"])
            if "must_have_features" in update_data and update_data["must_have_features"]:
                update_data["must_have_features"] = json.dumps(update_data["must_have_features"])

            crud.update_lead(db, lead.id, **update_data)

        else:
            # Only create new lead when we have contact info
            if extracted_data.get("email") or extracted_data.get("phone"):
                create_data = {k: v for k, v in extracted_data.items() if v is not None}
                create_data["status"] = lead_status
                if create_data.get("preferred_neighborhoods"):
                    create_data["preferred_neighborhoods"] = json.dumps(create_data["preferred_neighborhoods"])
                if create_data.get("must_have_features"):
                    create_data["must_have_features"] = json.dumps(create_data["must_have_features"])
                create_data["source_channel"] = SourceChannelEnum.WEBSITE
                create_data["source_identifier"] = session_id
                create_data["is_real_estate_related"] = True

                lead = crud.create_lead(db, **create_data)

        # Link conversation to lead and persist conversation messages
        try:
            if lead:
                db_conv = crud.get_conversation_by_session(db, session_id)
                if db_conv:
                    # Update messages and link lead if needed
                    crud.update_conversation_messages(db, session_id, messages_for_extraction)
                    if not db_conv.lead_id:
                        db_conv.lead_id = lead.id
                        db.commit()
                else:
                    # Create a new conversation record linked to the lead
                    crud.create_conversation(db, session_id, lead_id=lead.id)
                    crud.update_conversation_messages(db, session_id, messages_for_extraction)
            else:
                # No lead found/created — still persist conversation messages
                db_conv = crud.get_conversation_by_session(db, session_id)
                if db_conv:
                    crud.update_conversation_messages(db, session_id, messages_for_extraction)
                else:
                    crud.create_conversation(db, session_id)
                    crud.update_conversation_messages(db, session_id, messages_for_extraction)
        except Exception as conv_err:
            logger.error(f"Failed to persist conversation for session {session_id}: {conv_err}")

    except Exception as e:
        logger.error(f"Background lead extraction error for session {session_id}: {e}")
    finally:
        db.close()

# In-memory storage for session memories, mapping session_id to its ConversationBufferMemory
session_memories: Dict[str, object] = {}


def get_or_create_memory(session_id: str):
    """
    Return an existing memory for `session_id` or create one. Uses a simple
    dict-based approach for compatibility with LangChain 0.1+.
    """
    if session_id in session_memories:
        return session_memories[session_id]

    # Use SimpleChatMemory for all cases
    mem = SimpleChatMemory()

    session_memories[session_id] = mem
    return mem

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    response: str
    session_id: str
    lead_id: Optional[int] = None

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, db: Session = Depends(get_db), background_tasks: BackgroundTasks = None):
    """
    Advanced Chat Endpoint using a ReAct Agent and RAG.
    Integrated with Lead Extraction and Database Persistence.
    """
    logger.info(f"📥 Chat request: {request.message[:100]}... | Session: {request.session_id}")
    logger.info(f"🔍 LangChain available: {_LANGCHAIN_AVAILABLE} | ChatGroq available: {ChatGroq is not None}")
    
    settings = get_settings()
    
    try:
        # Ensure chat interactions always attach to a lead so the unified
        # conversation view can show every website message.
        lead_id: int
        lead = None
        try:
            db_conv = crud.get_conversation_by_session(db, request.session_id)
            if db_conv and db_conv.lead_id:
                lead = crud.get_lead(db, db_conv.lead_id)

            if lead is None:
                lead = crud.get_lead_by_source_identifier(
                    db,
                    source_channel=SourceChannelEnum.WEBSITE,
                    source_identifier=request.session_id,
                )

            if lead is None:
                lead = crud.create_lead(
                    db,
                    source_channel=SourceChannelEnum.WEBSITE,
                    source_identifier=request.session_id,
                    notes="Chat session started (website)",
                    current_stage=FollowUpStage.NEW_INQUIRY.value,
                    stage_changed_at=datetime.utcnow(),
                    last_contact_at=datetime.utcnow(),
                )

            lead_id = int(lead.id)
            logger.info("🔗 Lead linked for session=%s lead_id=%s", request.session_id, lead_id)

            # Keep the legacy session conversation table in sync.
            if db_conv is None:
                crud.create_conversation(db, session_id=request.session_id, lead_id=lead_id)
            elif db_conv.lead_id is None:
                db_conv.lead_id = lead_id
                db.commit()
        except Exception as link_err:
            # Don't break chat if lead linkage fails; unified conversations may miss this session.
            logger.warning("Lead linkage failed for session %s: %s", request.session_id, link_err)
            lead_id = 0

        if not settings.groq_api_key or "your_groq" in settings.groq_api_key:
            # Do not fail the entire endpoint in dev — log a warning and continue
            logger.warning("GROQ_API_KEY is not set; LLM/Groq calls will be disabled in this session.")
            
        # Initialize LLM (if available) and set up memory
        memory = get_or_create_memory(request.session_id)
        llm = None
        if _LANGCHAIN_AVAILABLE and ChatGroq is not None:
            try:
                llm = ChatGroq(
                    model="llama-3.1-8b-instant",
                    temperature=0.5,
                    max_tokens=1024,
                    groq_api_key=settings.groq_api_key
                )
            except Exception as llm_err:
                logger.warning(f"LLM initialization failed, falling back to simple response: {llm_err}")

        
        # 2. Define System Instructions
        system_prompt = (
            "You are RealtyFlow, a professional real estate AI assistant. \n"
            "You help clients find their dream homes and schedule property viewings. \n"
            "Be friendly, helpful, and professional. \n"
            "CRITICAL: When a user provides enough information to book a property showing, YOU MUST use the book_property_showing tool immediately. Do not ask more questions - just book it.\n\n"
            
            "PROPERTY SEARCH:\n"
            "When users ask about properties or homes, use the search_properties tool to find relevant listings. \n"
            "Always search for properties when users mention: \n"
            "- Budget or price range \n"
            "- Number of bedrooms/bathrooms \n"
            "- Specific features (pool, garage, backyard, etc.) \n"
            "- Neighborhoods or locations \n"
            "- General requests like 'show me homes' or 'what do you have available' \n\n"
            
            "Ask qualifying questions to better understand what they're looking for: \n"
            "- Full name \n"
            "- Email address \n"
            "- Phone number \n"
            "- Budget range \n"
            "- Timeline for moving \n\n"
            "- Pre-approval status (yes/no) \n\n"
            
            "PROPERTY SHOWINGS & BOOKING - USE THE TOOL IMMEDIATELY:\n"
            "When users provide: name + email + property address + date + time, use the book_property_showing tool RIGHT AWAY.\n"
            "Trigger phrases (use tool when you see these + have required info):\n"
            "- 'I want to see that property' \n"
            "- 'Can I schedule a tour?' \n"
            "- 'Book me an appointment' \n"
            "- 'I'd like to view this home' \n"
            "- 'I want to view [property] [when] [my info]' - USE TOOL IMMEDIATELY\n"
            "- Any clear booking request with all 5 required fields \n\n"
            
            "Required fields to book:\n"
            "1. Client name (e.g., 'Paul', 'Paul Olusola')\n"
            "2. Email (e.g., 'pauloski@gmail.com')\n"
            "3. Phone (optional but helpful)\n"
            "4. Date (e.g., 'tomorrow', 'next Monday', 'January 15')\n"
            "5. Time (e.g., '2 PM', '10:30 AM', '14:00')\n"
            "6. Property address (e.g., '123 Maple Street')\n\n"
            
            "When user provides all required info, call: book_property_showing with name, email, phone, date, time, property_address\n"
            "DO NOT skip this step. If you have the info, CALL THE TOOL.\n\n"
            
            "Remember the conversation context and refer back to details the user has shared. \n"
            "When presenting properties, highlight the ones that best match their stated criteria. \n"
            "If the search returns properties that are slightly above budget or outside the exact neighborhood, show them but inform the user. \n"
            "IMPORTANT: Once you have used the search tool, do not loop. Just present the best matches found or politely explain if nothing was found. \n"
            "If the search returns 'No properties found', inform the user and ask them to broaden their criteria instead of trying to search again with similar keywords."
        )

        # 3. Create Agent Prompt Template (no longer needed with langgraph)
        # The system prompt is now passed directly to the agent runnable

        # 4. Initialize Tools and Agent (when available). If LangChain or the
        # agent fails to initialize, fall back to a simple echo-style response
        # so that the endpoint remains responsive and lead capture still runs.
        ai_response = None
        if _LANGCHAIN_AVAILABLE and llm is not None and create_react_agent is not None:
            try:
                tools = [property_search_tool, booking_tool]
                logger.info(f"📋 Tools loaded: {[t.name for t in tools]}")
                agent_runnable = create_react_agent(llm, tools)

                logger.info(f"🤖 Invoking agent with input: {request.message}")
                # Format Chat History for the prompt
                chat_history_messages = memory.chat_memory.messages
                chat_history_str = ""
                for msg in chat_history_messages:
                    # Support both LangChain message objects and simple dicts
                    if isinstance(msg, dict):
                        prefix = "Human" if msg.get("role") == "user" else "AI"
                        content = msg.get("content", "")
                    else:
                        prefix = "Human" if (HumanMessage is not None and isinstance(msg, HumanMessage)) else "AI"
                        content = getattr(msg, "content", "")
                    chat_history_str += f"{prefix}: {content}\n"

                # Invoke agent runnable with messages API (compatible with newer LangChain)
                messages = [SystemMessage(content=system_prompt)]
                for msg in chat_history_messages:
                    if isinstance(msg, dict):
                        if msg.get("role") == "user":
                            messages.append(HumanMessage(content=msg.get("content", "")))
                        else:
                            messages.append(AIMessage(content=msg.get("content", "")))
                messages.append(HumanMessage(content=request.message))

                logger.info(f"📨 Invoking agent with {len(messages)} messages")
                # Hard timeout so the frontend doesn't spin forever if Groq/LangGraph stalls.
                try:
                    result = await asyncio.wait_for(
                        agent_runnable.ainvoke(
                            {"messages": messages},
                            config={"recursion_limit": 25},
                        ),
                        timeout=float(os.environ.get("CHAT_AGENT_TIMEOUT_SECONDS", "20") or "20"),
                    )
                except asyncio.TimeoutError:
                    logger.warning("Chat agent timed out for session=%s", request.session_id)
                    result = None
                logger.info(f"📩 Agent returned: {type(result)}")
                
                # Extract the text response from the result
                if result is None:
                    ai_response = _fallback_chat_reply(request.message)
                elif isinstance(result, dict) and "output" in result:
                    ai_response = result["output"]
                elif isinstance(result, dict) and "messages" in result:
                    # Get the last message
                    last_msg = result["messages"][-1]
                    ai_response = getattr(last_msg, "content", str(last_msg))
                else:
                    ai_response = str(result)
                
                logger.info(f"✅ Agent response: {ai_response[:200]}")
            except Exception as agent_err:
                logger.error(f"❌ Agent execution failed: {agent_err}", exc_info=True)
                import traceback
                logger.error(f"Traceback: {traceback.format_exc()}")
                logger.warning(f"Falling back to simple response")

        # Fallback simple response when LangChain/agent is unavailable
        if ai_response is None:
            ai_response = _fallback_chat_reply(request.message)

        # Deterministic qualification extraction in the request path so we always
        # capture website leads even when LLM extraction/background tasks fail.
        messages_for_extraction: List[Dict] = []
        try:
            for msg in memory.chat_memory.messages:
                if isinstance(msg, dict):
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                elif hasattr(msg, "type"):
                    role = "user" if getattr(msg, "type") == "human" else "assistant"
                    content = getattr(msg, "content", "")
                elif HumanMessage is not None and isinstance(msg, HumanMessage):
                    role = "user"
                    content = getattr(msg, "content", "")
                else:
                    role = "assistant"
                    content = getattr(msg, "content", str(msg))

                if content:
                    messages_for_extraction.append({"role": role, "content": content})
            messages_for_extraction.append({"role": "user", "content": request.message})

            chat_fields = lead_extractor.extract_chat_qualification_fields(messages_for_extraction)
            missing_fields = lead_extractor.get_missing_chat_qualification_fields(chat_fields)
            logger.info("🧾 Chat extracted fields session=%s -> %s", request.session_id, chat_fields)
            logger.info("❓ Chat missing fields session=%s -> %s", request.session_id, missing_fields)

            if lead_id:
                update_payload = {
                    "source_channel": SourceChannelEnum.WEBSITE,
                    "source_identifier": request.session_id,
                    "is_real_estate_related": True,
                    "last_contact_at": datetime.utcnow(),
                }
                for key in ("name", "email", "phone", "budget_min", "budget_max", "timeline"):
                    val = chat_fields.get(key)
                    if val not in (None, ""):
                        update_payload[key] = val

                pre_approved = chat_fields.get("pre_approved")
                if pre_approved is not None:
                    existing_meta = {}
                    try:
                        existing_meta = json.loads((lead.classification_notes or "{}")) if lead else {}
                    except Exception:
                        existing_meta = {}
                    existing_meta["pre_approved"] = bool(pre_approved)
                    update_payload["classification_notes"] = json.dumps(existing_meta)

                crud.update_lead(db, lead_id, **update_payload)
                logger.info("💾 Lead updated from chat session=%s lead_id=%s", request.session_id, lead_id)

            if missing_fields:
                qualification_prompt = lead_extractor.build_chat_qualification_prompt(missing_fields)
                if qualification_prompt:
                    ai_response = f"{ai_response}\n\n{qualification_prompt}"
            elif lead_id:
                ai_response = (
                    f"{ai_response}\n\n"
                    f"Great, I have your qualification details saved (lead ID: {lead_id})."
                )
        except Exception as qual_err:
            logger.error("Qualification flow failed session=%s: %s", request.session_id, qual_err, exc_info=True)

        # Persist unified conversation messages (inbound + outbound).
        if lead_id:
            try:
                crud.create_conversation_message(
                    db,
                    lead_id=lead_id,
                    type="chat",
                    channel="website",
                    direction="inbound",
                    sender="lead",
                    subject=None,
                    content=request.message,
                    metadata={"session_id": request.session_id},
                )
                crud.create_conversation_message(
                    db,
                    lead_id=lead_id,
                    type="chat",
                    channel="website",
                    direction="outbound",
                    sender="ai",
                    subject=None,
                    content=ai_response,
                    metadata={"session_id": request.session_id},
                )
            except Exception as conv_err:
                logger.warning("Failed saving unified chat messages for lead_id=%s: %s", lead_id, conv_err)

        # 8. Success: Save exchange to memory
        memory.chat_memory.add_user_message(request.message)
        memory.chat_memory.add_ai_message(ai_response)
        
        # 9. Schedule Lead Extraction and Persistence (fire-and-forget)
        try:
            # Convert messages to list of dicts for extractor (robust role handling)
            messages_for_extraction = []
            for msg in memory.chat_memory.messages:
                if isinstance(msg, dict):
                    # Simple dict message (from SimpleChatMemory or LangChain dict format)
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                elif hasattr(msg, 'type'):
                    # LangChain message object with type attribute
                    role = "user" if getattr(msg, 'type') == 'human' else "assistant"
                    content = getattr(msg, 'content', '')
                elif HumanMessage is not None and isinstance(msg, HumanMessage):
                    # LangChain HumanMessage object
                    role = "user"
                    content = getattr(msg, 'content', '')
                else:
                    # Unknown message type — treat as assistant
                    role = "assistant"
                    content = getattr(msg, 'content', str(msg))
                
                if content:
                    messages_for_extraction.append({"role": role, "content": content})

            # Use FastAPI BackgroundTasks to perform heavy work after responding to the user.
            # This ensures chat response latency is not impacted by lead extraction or DB I/O.
            if background_tasks is not None:
                background_tasks.add_task(_extract_and_persist_lead, request.session_id, messages_for_extraction)
            else:
                # Fallback: if BackgroundTasks is unavailable, run in-line but protected by try/except.
                _extract_and_persist_lead(request.session_id, messages_for_extraction)

        except Exception as leaf_err:
            # Log scheduling errors but do not block the user response
            logger.error(f"⚠️ Lead extraction scheduling failed: {leaf_err}")

        return ChatResponse(response=ai_response, session_id=request.session_id, lead_id=(lead_id or None))
        
    except Exception as e:
        logger.error(f"Error in chat endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=f"An error occurred: {str(e)}")

@router.delete("/chat/{session_id}")
async def clear_chat_session(session_id: str):
    """
    Deletes the conversation history for a specific session_id.
    """
    if session_id in session_memories:
        del session_memories[session_id]
        return {"message": f"Cleared memory for session {session_id}"}
    else:
        return {"message": f"No active session memory found for session {session_id}"}
