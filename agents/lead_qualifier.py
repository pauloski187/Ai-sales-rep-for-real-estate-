"""Intelligent lead qualification and scoring system."""

from typing import Dict, List, Optional
import re


class LeadQualifier:
    """Qualifies and scores leads based on provided information."""

    def calculate_lead_score(self, lead_data: Dict) -> int:
        """
        Calculate lead score from 0-100 based on qualification factors.
        """
        score = 0

        budget = lead_data.get("budget_min") or lead_data.get("budget_max")
        if budget:
            score += 30
            if budget >= 2000000:
                score += 20

        timeline = (lead_data.get("timeline") or "").lower()
        if any(word in timeline for word in ["asap", "urgent", "immediately", "now", "this week"]):
            score += 20
        elif any(word in timeline for word in ["month", "soon", "shortly"]):
            score += 10

        notes = (lead_data.get("notes") or "").lower()
        if any(word in notes for word in ["pre-approved", "pre approved", "financing ready", "cash buyer"]):
            score += 15

        if lead_data.get("bedrooms") or lead_data.get("preferred_neighborhoods"):
            score += 10

        if lead_data.get("phone"):
            score += 5

        email = lead_data.get("email", "")
        free_providers = ["gmail.com", "yahoo.com", "hotmail.com", "outlook.com"]
        if email and not any(provider in email.lower() for provider in free_providers):
            score += 5

        if any(word in notes for word in ["viewed", "viewing done", "saw the property", "second viewing"]):
            score += 5

        return min(score, 100)

    def classify_temperature(self, score: int) -> str:
        """Classify lead as hot/warm/cold based on score."""
        if score >= 80:
            return "hot"
        if score >= 50:
            return "warm"
        return "cold"

    def get_qualification_status(self, lead_data: Dict) -> str:
        """
        Determine if lead is fully qualified, partially qualified, or unqualified.
        """
        has_budget = bool(lead_data.get("budget_min") or lead_data.get("budget_max"))
        has_timeline = bool(lead_data.get("timeline"))
        has_location = bool(
            lead_data.get("preferred_neighborhoods")
            or lead_data.get("location_preference")
            or lead_data.get("location")
        )
        has_phone = bool(lead_data.get("phone"))

        count = sum([has_budget, has_timeline, has_location, has_phone])
        if count >= 3:
            return "fully_qualified"
        if count >= 1:
            return "partially_qualified"
        return "unqualified"

    def identify_missing_info(self, lead_data: Dict) -> List[str]:
        """Identify what information is still needed to qualify the lead."""
        missing = []

        if not (lead_data.get("budget_min") or lead_data.get("budget_max")):
            missing.append("budget")

        if not lead_data.get("timeline"):
            missing.append("timeline")

        if not (
            lead_data.get("preferred_neighborhoods")
            or lead_data.get("location_preference")
            or lead_data.get("location")
        ):
            missing.append("location")

        if not lead_data.get("phone"):
            missing.append("phone")

        notes = (lead_data.get("notes") or "").lower()
        if not any(word in notes for word in ["pre-approved", "financing", "cash", "mortgage"]):
            missing.append("financing_status")

        if not any(word in notes for word in ["first-time", "investor", "upgrading", "relocating"]):
            missing.append("buyer_type")

        return missing

    def generate_qualifying_questions(self, missing_info: List[str]) -> str:
        """
        Generate smart follow-up questions based on missing information.
        Returns formatted question text to include in email.
        """
        if not missing_info:
            return ""

        questions = {
            "budget": "What's your budget range for this purchase?",
            "timeline": "When are you looking to move in?",
            "location": "Which neighborhoods are you most interested in?",
            "phone": "Could you share your phone number so I can reach you quickly?",
            "financing_status": "Have you been pre-approved for a mortgage, or are you a cash buyer?",
            "buyer_type": "Is this your first property purchase, or are you an investor/upgrading?",
        }

        priority_order = ["budget", "timeline", "financing_status", "location", "buyer_type", "phone"]
        sorted_missing = [q for q in priority_order if q in missing_info][:3]
        if not sorted_missing:
            return ""

        question_text = "To help me find the perfect property for you, could you share:\n\n"
        for i, info_type in enumerate(sorted_missing, 1):
            question_text += f"{i}. {questions[info_type]}\n"
        question_text += "\nThis will help me show you properties that exactly match your needs!"
        return question_text

    def detect_objections(self, email_body: str) -> Optional[Dict]:
        """
        Detect objections or concerns in lead's message.
        Returns dict with objection type and details.
        """
        body_lower = (email_body or "").lower()

        if any(phrase in body_lower for phrase in ["too expensive", "over budget", "can't afford", "price is high"]):
            return {"type": "price_too_high", "details": "Lead expressed price concern"}

        if any(phrase in body_lower for phrase in ["too far", "different area", "prefer another"]):
            return {"type": "location_not_ideal", "details": "Lead wants different location"}

        if any(phrase in body_lower for phrase in ["too small", "need bigger", "more space"]):
            return {"type": "size_too_small", "details": "Lead needs larger property"}

        if any(phrase in body_lower for phrase in ["not ready", "maybe later", "next year"]):
            return {"type": "timeline_not_ready", "details": "Lead not ready to move forward yet"}

        return None

    def should_ask_questions(self, score: int, qualification_status: str) -> bool:
        """Determine if we should ask qualifying questions in the response."""
        if qualification_status == "unqualified":
            return True
        if qualification_status == "partially_qualified" and score >= 40:
            return True
        return False

    # Backward-compatible wrappers used in existing monitor code
    def classify_lead_temperature(self, score: int) -> str:
        return self.classify_temperature(score)

    def qualification_status(self, lead_data: Dict, score: int | None = None) -> str:
        return self.get_qualification_status(lead_data)

    def detect_if_qualified(self, email_body: str) -> bool:
        text = (email_body or "").lower()
        checks = [
            bool(re.search(r"\b(₦|\$|budget|million|k)\b", text)),
            bool(re.search(r"\b(today|tomorrow|week|month|asap|move in)\b", text)),
            bool(re.search(r"\b(pre-?approved|mortgage|financing|cash buyer)\b", text)),
            bool(re.search(r"\b(\+?\d[\d\-\s\(\)]{7,})\b", text)),
        ]
        return sum(1 for c in checks if c) >= 3
