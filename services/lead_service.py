import json
import re

from backend.database.models import LeadTemperature
from backend.utils.helpers import find_email, find_phone


class LeadService:
    BUDGET_RE = re.compile(r"\$?\s*(\d{2,3}(?:,\d{3})+|\d{2,9})(?:\s*(k|m))?", re.I)

    def extract_fields(self, text: str) -> dict:
        text = text or ""
        low = text.lower()

        name = None
        m = re.search(r"(?:my name is|i am|i'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text)
        if m:
            name = m.group(1)

        email = find_email(text)
        phone = find_phone(text)

        budget_max = None
        budget_match = self.BUDGET_RE.search(low)
        if budget_match:
            amount = float(budget_match.group(1).replace(",", ""))
            suffix = (budget_match.group(2) or "").lower()
            if suffix == "k":
                amount *= 1000
            elif suffix == "m":
                amount *= 1000000
            if amount >= 50000:
                budget_max = int(amount)

        timeline = None
        if re.search(r"\b(now|asap|immediately|this month)\b", low):
            timeline = "ready now"
        elif re.search(r"\b(1|2|3)\s*-?\s*months?\b|next few months", low):
            timeline = "1-3 months"
        elif re.search(r"\b(4|5|6)\s*-?\s*months?\b", low):
            timeline = "3-6 months"
        elif re.search(r"\b(7|8|9|10|11|12)\s*-?\s*months?|next year\b", low):
            timeline = "6-12 months"
        elif re.search(r"just browsing|exploring|no rush", low):
            timeline = "just browsing"

        pre_approved = None
        if re.search(r"pre[- ]?approved", low):
            pre_approved = True
        elif re.search(r"not pre[- ]?approved|not approved", low):
            pre_approved = False

        neighborhoods = []
        for marker in ["in ", "near ", "around "]:
            idx = low.find(marker)
            if idx != -1:
                frag = text[idx + len(marker) : idx + len(marker) + 40].strip(" ,.")
                if frag:
                    neighborhoods.append(frag)

        return {
            "name": name,
            "email": email,
            "phone": phone,
            "budget_max": budget_max,
            "timeline": timeline,
            "pre_approved": pre_approved,
            "preferred_neighborhoods": neighborhoods,
        }

    def score_lead(self, payload: dict) -> tuple[int, LeadTemperature]:
        score = 0

        if payload.get("budget_min") or payload.get("budget_max"):
            score += 25
        if payload.get("email"):
            score += 20
        if payload.get("phone"):
            score += 15
        if payload.get("pre_approved") is True:
            score += 25
        if payload.get("timeline") == "ready now":
            score += 20
        elif payload.get("timeline") == "1-3 months":
            score += 12
        elif payload.get("timeline") == "3-6 months":
            score += 6

        if payload.get("timeline") in {"ready now", "1-3 months"} and payload.get("pre_approved"):
            return min(score, 100), LeadTemperature.HOT
        if payload.get("timeline") in {"3-6 months", "6-12 months"}:
            return min(score, 100), LeadTemperature.WARM
        if score >= 60:
            return min(score, 100), LeadTemperature.WARM
        return min(score, 100), LeadTemperature.COLD

    def normalize_for_db(self, payload: dict) -> dict:
        neighborhoods = payload.get("preferred_neighborhoods") or []
        if isinstance(neighborhoods, list):
            neighborhoods = json.dumps([n for n in neighborhoods if n])
        return {**payload, "preferred_neighborhoods": neighborhoods}
