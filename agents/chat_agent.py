import asyncio
import re
from collections import defaultdict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.prebuilt import create_react_agent

from backend.agents.prompts import SYSTEM_PROMPT
from backend.agents.tools import TOOLS
from backend.config import get_settings
from backend.database import crud
from backend.database.connection import SessionLocal
from backend.rag.retriever import semantic_property_search
from backend.services.groq_service import GroqService
from backend.services.lead_service import LeadService


class RealtyChatAgent:
    def __init__(self):
        self.settings = get_settings()
        self.lead_service = LeadService()
        self.memory: dict[str, list] = defaultdict(list)
        self.max_iterations = 3
        self.agent_timeout_seconds = 10
        self._llm = None

        if self.settings.GROQ_API_KEY:
            self._llm = GroqService().client
            self._agent = create_react_agent(self._llm, TOOLS)
        else:
            self._agent = None

    def _load_session_history(self, session_id: str) -> list:
        db = SessionLocal()
        try:
            rows = crud.get_session_conversation(db, session_id=session_id, limit=None)
        finally:
            db.close()

        history: list = []
        for row in rows:
            role = (getattr(row, "role", "") or "").lower()
            text = getattr(row, "message", "") or ""
            if not text:
                continue
            if role == "assistant":
                history.append(AIMessage(content=text))
            else:
                history.append(HumanMessage(content=text))
        return history

    def _persist_lead_from_message(self, session_id: str, message: str) -> int | None:
        extracted = self.lead_service.extract_fields(message)
        payload = {
            "name": extracted.get("name"),
            "email": extracted.get("email"),
            "phone": extracted.get("phone"),
            "budget_max": extracted.get("budget_max"),
            "timeline": extracted.get("timeline"),
            "pre_approved": extracted.get("pre_approved"),
            "preferred_neighborhoods": extracted.get("preferred_neighborhoods", []),
            "source": "website",
            "source_session_id": session_id,
        }
        score, temperature = self.lead_service.score_lead(payload)
        payload["lead_score"] = score
        payload["temperature"] = temperature
        payload = self.lead_service.normalize_for_db(payload)

        db = SessionLocal()
        try:
            lead = crud.create_or_update_lead(db, payload)
            return lead.id
        finally:
            db.close()

    def _fallback_reply(self, message: str) -> str:
        if "book" in message.lower() or "viewing" in message.lower():
            return (
                "I can help schedule that showing. Share your name, email, property address, "
                "and preferred date/time, and I will book it."
            )
        return (
            "I can help you find the best options. Tell me your budget, timeline, "
            "pre-approval status, and preferred neighborhoods."
        )

    def _extract_text_content(self, content) -> str:
        if isinstance(content, str):
            return content.strip()
        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, str):
                    parts.append(item)
                elif isinstance(item, dict):
                    text = item.get("text")
                    if text:
                        parts.append(str(text))
            return "\n".join(p.strip() for p in parts if p and p.strip()).strip()
        return str(content).strip()

    def _looks_like_tool_leak(self, text: str) -> bool:
        raw = (text or "").strip()
        if not raw:
            return True
        patterns = [
            r"^\s*[a-zA-Z_][\w]*\s*>\s*\{",
            r"^\s*search_properties\s*>\s*\{",
            r"^\s*save_lead\s*>\s*\{",
            r"^\s*book_appointment\s*>\s*\{",
            r"\"tool_calls\"",
            r"^Tool:\s",
        ]
        return any(re.search(p, raw, flags=re.I) for p in patterns)

    def _is_property_search_intent(self, text: str) -> bool:
        low = (text or "").lower()
        keywords = [
            "property",
            "properties",
            "listing",
            "listings",
            "apartment",
            "house",
            "bedroom",
            "neighborhood",
            "budget",
            "price",
            "options",
            "available",
        ]
        return any(k in low for k in keywords)

    def _build_search_params(self, session_id: str, message: str) -> dict:
        history = self.memory.get(session_id, [])
        user_texts = [m.content for m in history if isinstance(m, HumanMessage)]
        user_texts.append(message)
        combined = "\n".join(t for t in user_texts if isinstance(t, str) and t.strip())

        budget_max = None
        neighborhood = None
        for text in user_texts:
            extracted = self.lead_service.extract_fields(text if isinstance(text, str) else "")
            if extracted.get("budget_max") is not None:
                budget_max = extracted["budget_max"]
            neighborhoods = extracted.get("preferred_neighborhoods") or []
            if neighborhoods:
                neighborhood = neighborhoods[-1]

        bedrooms = None
        for text in reversed(user_texts):
            raw = text if isinstance(text, str) else ""
            m = re.search(r"\b(\d+)\s*[- ]?\s*(?:bed|bedroom|br)\b", raw, re.I)
            if m:
                bedrooms = int(m.group(1))
                break

        return {
            "query": combined or message,
            "max_price": budget_max,
            "bedrooms": bedrooms,
            "neighborhood": neighborhood,
        }

    def _search_fallback_reply(self, session_id: str, message: str) -> str:
        if not self._is_property_search_intent(message):
            return self._fallback_reply(message)

        params = self._build_search_params(session_id, message)
        try:
            results = semantic_property_search(
                params["query"],
                k=5,
                max_price=params["max_price"],
                bedrooms=params["bedrooms"],
                neighborhood=params["neighborhood"],
            )
        except Exception:
            return (
                "I can help with that search, but I couldn't fetch listings right now. "
                "Please try again in a moment, and I can still narrow options by your budget and location."
            )

        if not results:
            return (
                "I couldn't find a strong match yet. I can broaden the search and send alternatives "
                "near your budget and preferred area."
            )

        lines = ["Here are a few options that match what you've shared:"]
        for item in results[:3]:
            metadata = item.get("metadata") or {}
            address = metadata.get("address") or metadata.get("title") or metadata.get("name") or "Property option"
            price = metadata.get("price")
            beds = metadata.get("bedrooms")
            neighborhood = metadata.get("neighborhood")

            details = [address]
            if beds is not None:
                details.append(f"{beds} bed")
            if neighborhood:
                details.append(str(neighborhood))
            if price is not None:
                details.append(f"${int(price):,}")

            lines.append(f"- {', '.join(details)}")

        lines.append("If you want, I can refine this by timeline, commute area, or property type.")
        return "\n".join(lines)

    async def respond(self, session_id: str, message: str) -> tuple[str, int | None]:
        lead_id = self._persist_lead_from_message(session_id, message)

        db = SessionLocal()
        try:
            crud.create_conversation_message(db, session_id=session_id, role="user", message=message, lead_id=lead_id)
        finally:
            db.close()

        # Always rebuild memory from DB so every invocation contains full session history.
        db_history = self._load_session_history(session_id)
        self.memory[session_id] = list(db_history)

        if self._agent is None:
            reply = self._search_fallback_reply(session_id, message)
        else:
            history = self.memory[session_id]
            # Current user message was already persisted; history includes it.
            messages = [SystemMessage(content=SYSTEM_PROMPT), *history]
            try:
                result = await asyncio.wait_for(
                    self._agent.ainvoke(
                        {"messages": messages},
                        config={"recursion_limit": self.max_iterations},
                    ),
                    timeout=self.agent_timeout_seconds,
                )
                reply = ""
                if isinstance(result, dict) and result.get("messages"):
                    for msg in reversed(result["messages"]):
                        if not isinstance(msg, AIMessage):
                            continue
                        if getattr(msg, "tool_calls", None):
                            continue
                        text = self._extract_text_content(getattr(msg, "content", ""))
                        if text and not self._looks_like_tool_leak(text):
                            reply = text
                            break

                if not reply:
                    candidate = self._extract_text_content(str(result))
                    if candidate and not self._looks_like_tool_leak(candidate):
                        reply = candidate

                if not reply or self._looks_like_tool_leak(reply):
                    reply = self._search_fallback_reply(session_id, message)
            except (asyncio.TimeoutError, TimeoutError, Exception):
                reply = "I apologize, I ran into an issue. Could you please repeat your last message?"

        db = SessionLocal()
        try:
            crud.create_conversation_message(db, session_id=session_id, role="assistant", message=reply, lead_id=lead_id)
        finally:
            db.close()

        # Refresh memory from DB so future turns always use persisted conversation state.
        self.memory[session_id] = self._load_session_history(session_id)

        return reply, lead_id
