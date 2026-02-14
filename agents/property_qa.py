"""Intelligent property Q&A handler."""

import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional

from langchain_groq import ChatGroq

from backend.config import get_settings


class PropertyQAAgent:
    """Handles common real estate questions with intelligent responses."""

    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger(__name__)
        self.follow_up_tasks: List[Dict] = []
        self.knowledge: Dict = {}
        self.llm = None
        self.load_knowledge_base()
        self._init_llm()

    def _init_llm(self) -> None:
        settings = get_settings()
        api_key = settings.groq_api_key or settings.GROQ_API_KEY
        if not api_key:
            self.logger.warning("PropertyQAAgent initialized without GROQ API key")
            return
        try:
            self.llm = ChatGroq(
                api_key=api_key,
                model_name="llama-3.3-70b-versatile",
                temperature=0.3,
            )
        except Exception as exc:
            self.logger.warning("PropertyQAAgent LLM init failed: %s", exc)

    def load_knowledge_base(self) -> None:
        """Load property knowledge from JSON file."""
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        preferred = os.path.join(base_dir, "data", "property_knowledge.json")
        fallback = os.path.join(base_dir, "data", "property_knowledge_base.json")
        try:
            path = preferred if os.path.exists(preferred) else fallback
            with open(path, "r", encoding="utf-8") as f:
                self.knowledge = json.load(f)
        except Exception:
            # Default knowledge if file doesn't exist
            self.knowledge = {
                "neighborhoods": {
                    "Victoria Island": {
                        "description": "Premier business district with luxury apartments and penthouses",
                        "average_price": "N60-100M",
                        "highlights": ["Business hub", "Fine dining", "Beach access"],
                    },
                    "Lekki": {
                        "description": "Prime waterfront area with modern estates and shopping",
                        "average_price": "N50-80M",
                        "highlights": ["Beach access", "The Palms mall", "Family-friendly"],
                    },
                },
                "payment_options": [
                    "Full cash payment (5-10% discount)",
                    "Mortgage financing (GTBank, Access, First Bank)",
                    "Installment plans (30% down, up to 24 months)",
                ],
                "commission": "5% (negotiable for high-value properties)",
            }

    def has_question(self, email_body: str) -> bool:
        return bool(self.detect_questions(email_body))

    def detect_questions(self, email_body: str) -> List[Dict]:
        """Extract all questions from email."""
        questions: List[Dict] = []
        if not email_body:
            return questions

        # Split by question marks and newlines
        potential_questions = re.split(r"[?\n]", email_body)

        for q in potential_questions:
            q = q.strip()
            if not q or len(q) < 8:
                continue

            q_type = self.classify_question(q)
            if q_type:
                questions.append({"text": q, "type": q_type})

        return questions

    def classify_question(self, text: str) -> Optional[str]:
        """Classify a single question."""
        text_lower = (text or "").lower()

        patterns = {
            "availability": r"(still available|is it available|available)",
            "price": r"(price|cost|how much|expensive|negotiat|discount)",
            "features": r"(pool|gym|parking|bedroom|bathroom|amenity|feature)",
            "location": r"(neighborhood|neighbourhood|area|nearby|close to|location)",
            "payment": r"(payment|installment|instalment|mortgage|financing|down payment)",
            "seller_inquiry": r"(commission|fee|charge|list my property|sell my property|listing process)",
            "viewing": r"(view|showing|tour|visit|see|book|schedule)",
            "general": r"(what|how|when|where|which|can|do|does|is|are)",
        }

        for q_type, pattern in patterns.items():
            if re.search(pattern, text_lower):
                return q_type
        return None

    def detect_question_type(self, email_body: str) -> str:
        """Compatibility wrapper used by lead_monitor."""
        return self.classify_question(email_body) or "general"

    def _lead_budget_text(self, lead_info: Dict) -> str:
        budget_min = lead_info.get("budget_min")
        budget_max = lead_info.get("budget_max")
        budget = lead_info.get("budget")
        if budget_min and budget_max:
            return f"N{budget_min:,} - N{budget_max:,}"
        if budget:
            return str(budget)
        return "not specified"

    def _infer_neighborhood(self, email_body: str, lead_info: Dict) -> Optional[str]:
        preferred = lead_info.get("location_preference") or lead_info.get("location")
        if isinstance(preferred, str) and preferred.strip():
            return preferred.strip()
        lower_body = (email_body or "").lower()
        for neighborhood in (self.knowledge.get("neighborhoods") or {}).keys():
            if neighborhood.lower() in lower_body:
                return neighborhood
        return None

    def _create_follow_up_task(self, question_type: str, email_body: str, lead_info: Dict) -> None:
        self.follow_up_tasks.append(
            {
                "type": "follow_up",
                "question_type": question_type,
                "lead_name": lead_info.get("name"),
                "lead_email": lead_info.get("email"),
                "question_excerpt": (email_body or "").strip()[:240],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "open",
            }
        )

    def _fallback_answer(self, question_type: str, email_body: str, lead_info: Dict) -> str:
        self._create_follow_up_task(question_type, email_body, lead_info)
        return "Thank you for your question. I will follow up with the exact information shortly."

    def answer_question(self, question_type: str, email_body: str, lead_info: Dict) -> str:
        """Generate intelligent answer for a specific question."""
        neighborhoods = self.knowledge.get("neighborhoods") or {}
        payment_options = self.knowledge.get("payment_options") or []
        commission = self.knowledge.get("commission") or self.knowledge.get("commission_rates")
        typical_features = self.knowledge.get("typical_features") or []

        neighborhood = self._infer_neighborhood(email_body, lead_info) or "Victoria Island"
        neighborhood_info = neighborhoods.get(neighborhood) or neighborhoods.get(neighborhood.title()) or {}
        budget_text = self._lead_budget_text(lead_info)

        answers = {
            "availability": "Yes, we currently have active listings that may match your request. I can share the best available options once I confirm your exact criteria.",
            "price": (
                f"Properties in {neighborhood} typically range around "
                f"{neighborhood_info.get('average_price', 'market rate')}.\n\n"
                f"Based on your budget ({budget_text}), I can shortlist the closest matching options and negotiable listings."
            ),
            "features": (
                "Most comparable properties include:\n"
                + "\n".join([f"- {f}" for f in typical_features[:6]])
                if typical_features
                else "Feature sets vary by listing. I can confirm exact amenities for your preferred property."
            ),
            "location": (
                f"{neighborhood} is {neighborhood_info.get('description', 'a strong residential and investment location')}.\n\n"
                + (
                    "Key highlights:\n" + "\n".join([f"- {h}" for h in neighborhood_info.get("highlights", [])])
                    if neighborhood_info.get("highlights")
                    else "I can also share commute time, schools, and nearby amenities based on your preference."
                )
            ),
            "payment": (
                "We offer flexible payment options:\n\n"
                + "\n".join([f"- {opt}" for opt in payment_options])
                + "\n\nWhich payment method works best for you?"
                if payment_options
                else self._fallback_answer("payment", email_body, lead_info)
            ),
            "seller_inquiry": (
                f"Our standard commission is {commission}.\n\n"
                "We also support valuation, listing, marketing, and buyer qualification end-to-end."
                if commission
                else self._fallback_answer("seller_inquiry", email_body, lead_info)
            ),
            "viewing": "I can help with that. I will confirm your preferred viewing time in the booking section below.",
        }

        if question_type in answers:
            return answers[question_type]

        if self.llm:
            prompt = f"""You are Paul Olusola, a professional real estate agent in Lagos, Nigeria.

A lead asked: "{email_body}"

Lead context: {json.dumps(lead_info, ensure_ascii=True)}
Question type: {question_type}
Knowledge base: {json.dumps(self.knowledge, ensure_ascii=True)}

Generate a helpful, specific response in 2-4 short sentences.
If details are uncertain, politely promise a follow-up.
Do not include greetings or signature."""
            try:
                response = self.llm.invoke(prompt)
                content = (response.content or "").strip()
                if content:
                    return content
            except Exception as exc:
                self.logger.warning("PropertyQAAgent LLM answer failed: %s", exc)

        return self._fallback_answer(question_type, email_body, lead_info)

    def generate_qa_response(self, email_body: str, lead_info: Dict) -> Optional[str]:
        """Generate complete Q&A response if questions exist."""
        questions = self.detect_questions(email_body)
        if not questions:
            return None

        qa_parts = []
        seen = set()
        for q in questions:
            key = (q["text"].lower(), q["type"])
            if key in seen:
                continue
            seen.add(key)
            answer = self.answer_question(q["type"], q["text"], lead_info)
            qa_parts.append(f"Q: {q['text']}?\nA: {answer}")

        return "\n\n".join(qa_parts) if qa_parts else None
