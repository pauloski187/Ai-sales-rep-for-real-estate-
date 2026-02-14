"""Property matching and alternative suggestion system."""

from pathlib import Path
from typing import Dict, List, Optional
import json
import re


class PropertyMatcher:
    """Finds and suggests alternative properties based on lead preferences and objections."""

    def __init__(self):
        self.neighborhoods: Dict = {}
        self.load_property_data()

    def load_property_data(self):
        """Load property database from JSON."""
        try:
            root = Path(__file__).resolve().parents[1]
            knowledge_path = root / "data" / "property_knowledge.json"
            with open(knowledge_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.neighborhoods = data.get("neighborhoods", {})
        except FileNotFoundError:
            self.neighborhoods = {}

    def detect_objection(self, email_body: str) -> Optional[Dict]:
        """
        Detect objections in email and return type + details.
        """
        body_lower = (email_body or "").lower()

        price_phrases = [
            "too expensive",
            "over budget",
            "over my budget",
            "can't afford",
            "price is high",
            "too much",
            "cheaper",
        ]
        if any(phrase in body_lower for phrase in price_phrases):
            severity = "high" if any(p in body_lower for p in ["can't afford", "way too"]) else "medium"
            return {
                "type": "price_too_high",
                "details": "Lead expressed budget concern",
                "severity": severity,
            }

        location_phrases = [
            "too far",
            "different area",
            "prefer another",
            "not ideal location",
            "wrong neighborhood",
        ]
        if any(phrase in body_lower for phrase in location_phrases):
            return {
                "type": "location_not_ideal",
                "details": "Lead wants different location",
                "severity": "medium",
            }

        size_phrases = ["too small", "need bigger", "more space", "larger property"]
        if any(phrase in body_lower for phrase in size_phrases):
            return {
                "type": "size_too_small",
                "details": "Lead needs larger property",
                "severity": "medium",
            }

        timeline_phrases = ["not ready", "maybe later", "next year", "too soon", "need time"]
        if any(phrase in body_lower for phrase in timeline_phrases):
            return {
                "type": "timeline_concern",
                "details": "Lead not ready to proceed immediately",
                "severity": "low",
            }

        return None

    def find_alternatives(
        self,
        lead_budget: Optional[int],
        current_location: Optional[str],
        objection_type: str,
        bedrooms: Optional[int] = None,
    ) -> List[Dict]:
        """Find alternative properties based on objection type."""
        alternatives: List[Dict] = []
        budget = self._normalize_budget(lead_budget)

        if objection_type == "price_too_high":
            if budget:
                alternatives = self._find_budget_alternatives(budget, current_location, bedrooms)
        elif objection_type == "location_not_ideal":
            alternatives = self._find_location_alternatives(current_location, budget)
        elif objection_type == "size_too_small":
            alternatives = self._find_size_alternatives(budget, bedrooms)

        return alternatives[:3]

    def _normalize_budget(self, value) -> Optional[int]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            digits = re.sub(r"[^\d]", "", value)
            if digits:
                return int(digits)
        return None

    def _find_budget_alternatives(
        self,
        budget: int,
        current_location: Optional[str],
        bedrooms: Optional[int],
    ) -> List[Dict]:
        """Find properties within budget in more affordable areas."""
        alternatives = []
        affordable_order = [
            ("Ajah", "₦30-50M", 30000000),
            ("Lekki", "₦50-80M", 50000000),
            ("Victoria Island", "₦60-100M", 60000000),
            ("Ikoyi", "₦70-120M", 70000000),
        ]

        for area, price_range, min_price in affordable_order:
            if min_price <= budget and area != current_location:
                neighborhood_info = self.neighborhoods.get(area, {})
                alternatives.append(
                    {
                        "neighborhood": area,
                        "price_range": price_range,
                        "description": neighborhood_info.get("description", "Great area in Lagos"),
                        "highlights": neighborhood_info.get("highlights", []),
                        "estimated_price": f"₦{budget / 1000000:.1f}M properties available",
                        "reason": f"More affordable than {current_location or 'your current choice'}",
                    }
                )

        if not alternatives:
            # If budget is below typical threshold, still suggest nearest affordable areas.
            for area, price_range, _ in affordable_order:
                if area == current_location:
                    continue
                neighborhood_info = self.neighborhoods.get(area, {})
                alternatives.append(
                    {
                        "neighborhood": area,
                        "price_range": price_range,
                        "description": neighborhood_info.get("description", "Great area in Lagos"),
                        "highlights": neighborhood_info.get("highlights", []),
                        "estimated_price": f"Closest available options around {price_range}",
                        "reason": "Most affordable alternatives currently available",
                    }
                )
                if len(alternatives) >= 2:
                    break

        return alternatives

    def _find_location_alternatives(
        self,
        current_location: Optional[str],
        budget: Optional[int],
    ) -> List[Dict]:
        """Find alternative neighborhoods with similar features."""
        alternatives = []
        current_location_norm = (current_location or "").strip()
        current_info = self.neighborhoods.get(current_location_norm, {})
        similar = current_info.get("similar_areas", []) if isinstance(current_info, dict) else []

        if not similar:
            similar = [area for area in self.neighborhoods.keys() if area != current_location_norm][:3]

        for area in similar[:3]:
            if area in self.neighborhoods:
                info = self.neighborhoods[area]
                alternatives.append(
                    {
                        "neighborhood": area,
                        "price_range": info.get("average_price", "Contact for pricing"),
                        "description": info.get("description", "Great area with strong demand"),
                        "highlights": info.get("highlights", []),
                        "reason": f"Similar to {current_location_norm or 'your preferred area'} with great amenities",
                    }
                )

        return alternatives

    def _find_size_alternatives(
        self,
        budget: Optional[int],
        current_bedrooms: Optional[int],
    ) -> List[Dict]:
        """Suggest larger properties or better layouts."""
        alternatives = []
        if current_bedrooms:
            larger_bedrooms = current_bedrooms + 1
            alternatives.append(
                {
                    "property_type": f"{larger_bedrooms}-bedroom apartment",
                    "description": f"Spacious {larger_bedrooms}BR with modern layout",
                    "estimated_price": f"₦{((budget or 50000000) * 1.2) / 1000000:.1f}M",
                    "reason": "More space for growing family",
                }
            )

        return alternatives

    def generate_suggestion_email(
        self,
        lead_name: str,
        objection: Dict,
        alternatives: List[Dict],
    ) -> str:
        """Generate professional email with alternative suggestions."""
        objection_type = objection["type"]
        openings = {
            "price_too_high": (
                f"Hi {lead_name},\n\nI understand budget is important! "
                "Let me show you some excellent alternatives that offer great value:"
            ),
            "location_not_ideal": f"Hi {lead_name},\n\nNo problem! Here are some fantastic neighborhoods you might love:",
            "size_too_small": f"Hi {lead_name},\n\nI have some larger properties that might be perfect for you:",
            "timeline_concern": f"Hi {lead_name},\n\nI completely understand! Let's stay in touch. Meanwhile, here are some options to consider:",
        }
        message = openings.get(objection_type, f"Hi {lead_name},\n\nLet me suggest some alternatives:\n\n")

        for i, alt in enumerate(alternatives, 1):
            if "neighborhood" in alt:
                message += f"\n{i}. {alt['neighborhood']} - {alt['price_range']}\n"
                message += f"   {alt['description']}\n"
                if alt.get("highlights"):
                    message += f"   Key features: {', '.join(alt['highlights'][:3])}\n"
            elif "property_type" in alt:
                message += f"\n{i}. {alt['property_type']}\n"
                message += f"   {alt['description']}\n"
                message += f"   Est. price: {alt['estimated_price']}\n"

        if objection_type == "price_too_high":
            message += "\n\nI can also discuss flexible payment plans or negotiate with sellers on your behalf."
        elif objection_type == "location_not_ideal":
            message += "\n\nWould you like to schedule viewings for any of these areas?"
        else:
            message += "\n\nLet me know which option interests you most!"

        return message
