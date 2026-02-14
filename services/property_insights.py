from __future__ import annotations

import json
import logging
from pathlib import Path
from statistics import mean
from typing import Any, Dict, List, Optional

from backend.config import get_settings
from backend.database import models

LOGGER = logging.getLogger(__name__)


class PropertyInsightsService:
    """AI + rule-based insights for listing analysis and lead matching."""

    def __init__(self) -> None:
        self._groq_client = None
        self._groq_enabled = False
        settings = get_settings()
        api_key = settings.groq_api_key or settings.GROQ_API_KEY
        if api_key:
            try:
                from groq import Groq

                self._groq_client = Groq(api_key=api_key)
                self._groq_enabled = True
            except Exception as exc:
                LOGGER.warning("Groq client init failed for PropertyInsightsService: %s", exc)

    def analyze_pricing(self, property_data: Dict[str, Any], market_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate pricing analysis with AI fallback."""
        price = float(property_data.get("price") or 0)
        market_avg = float(market_data.get("average_price") or 0)
        gap = price - market_avg if market_avg else 0.0
        gap_pct = (gap / market_avg * 100.0) if market_avg else 0.0

        if market_avg == 0:
            position = "unknown"
        elif gap_pct >= 10:
            position = "above_market"
        elif gap_pct <= -10:
            position = "below_market"
        else:
            position = "market_aligned"

        default_analysis = (
            f"Listing is {abs(gap_pct):.1f}% "
            f"{'above' if gap_pct > 0 else 'below' if gap_pct < 0 else 'at'} "
            f"the local average in {property_data.get('location', 'this market')}."
        )

        ai_analysis = self._ask_groq(
            "You are a real estate pricing analyst. Respond in 2 concise sentences.",
            {
                "property": property_data,
                "market_data": market_data,
                "required_fields": [
                    "pricing_position",
                    "short_analysis",
                    "negotiation_outlook",
                ],
            },
        )

        return {
            "pricing_position": position,
            "market_average_price": round(market_avg, 2),
            "property_price": round(price, 2),
            "price_gap": round(gap, 2),
            "price_gap_pct": round(gap_pct, 2),
            "analysis": ai_analysis or default_analysis,
            "ai_enabled": bool(ai_analysis),
        }

    def get_market_trends(self, location: str) -> Dict[str, Any]:
        """Return simple trend snapshot based on local JSON inventory."""
        all_props = self._load_properties()
        location_lc = (location or "").lower()
        local = [p for p in all_props if location_lc in str(p.get("location", "")).lower()]
        if not local:
            local = all_props

        prices = [float(p.get("price") or 0) for p in local if p.get("price") is not None]
        ppsf_values = []
        for p in local:
            try:
                price = float(p.get("price") or 0)
                sqft = float(p.get("sqft") or 0)
                if price > 0 and sqft > 0:
                    ppsf_values.append(price / sqft)
            except Exception:
                continue

        avg_price = mean(prices) if prices else 0.0
        median_price = sorted(prices)[len(prices) // 2] if prices else 0.0
        avg_ppsf = mean(ppsf_values) if ppsf_values else 0.0

        if avg_ppsf >= 450:
            trend = "high-demand"
        elif avg_ppsf >= 250:
            trend = "stable"
        else:
            trend = "value-market"

        return {
            "location": location,
            "inventory_count": len(local),
            "average_price": round(avg_price, 2),
            "median_price": round(median_price, 2),
            "average_price_per_sqft": round(avg_ppsf, 2),
            "trend_signal": trend,
        }

    def generate_recommendations(self, property_data: Dict[str, Any]) -> Dict[str, Any]:
        """Generate practical listing optimization recommendations."""
        recs: List[str] = []

        features = [str(f).lower() for f in property_data.get("features", [])]
        if "garage" not in " ".join(features):
            recs.append("Highlight nearby parking options and commute convenience in listing copy.")
        if "updated" not in " ".join(features) and "modern" not in " ".join(features):
            recs.append("Add recent upgrade details (kitchen, baths, systems) to improve buyer confidence.")
        if not property_data.get("images"):
            recs.append("Add at least 8 high-quality photos (exterior, kitchen, living, bedrooms, baths).")
        else:
            recs.append("Lead with strongest hero image and reorder gallery for buyer flow (entry to private spaces).")

        if float(property_data.get("price") or 0) > 1000000:
            recs.append("Offer pre-qualified private tour slots to increase serious-buyer conversion.")
        else:
            recs.append("Run weekend open-house campaign and emphasize financing-friendly positioning.")

        ai_text = self._ask_groq(
            "You are a real estate listing strategist. Return 3 concise recommendations.",
            {"property": property_data},
        )
        if ai_text:
            recs.append(ai_text)

        return {"recommendations": recs[:5], "ai_enabled": bool(ai_text)}

    def match_leads_to_property(self, property_id: int, db) -> List[Dict[str, Any]]:
        """Find leads with the best fit score for a given property."""
        prop = self._get_property_by_id(property_id)
        if not prop:
            return []

        leads = db.query(models.Lead).all()
        matches: List[Dict[str, Any]] = []

        for lead in leads:
            score = 0
            reasons: List[str] = []

            budget_min = lead.budget_min
            budget_max = lead.budget_max
            prop_price = float(prop.get("price") or 0)
            if budget_min and budget_max and budget_min <= prop_price <= budget_max:
                score += 40
                reasons.append("Price is within lead budget range.")
            elif budget_max and prop_price <= budget_max:
                score += 30
                reasons.append("Property is below lead max budget.")
            elif budget_min and prop_price >= budget_min:
                score += 15
                reasons.append("Property is above lead minimum budget.")

            if lead.bedrooms and int(prop.get("bedrooms") or 0) >= int(lead.bedrooms):
                score += 25
                reasons.append("Bedroom count meets requested minimum.")

            neighborhoods = self._coerce_list(lead.preferred_neighborhoods)
            location_blob = f"{prop.get('location', '')} {prop.get('neighborhood', '')}".lower()
            if neighborhoods and any(n.lower() in location_blob for n in neighborhoods):
                score += 25
                reasons.append("Location overlaps with preferred neighborhoods.")

            if lead.temperature == models.LeadStatus.HOT:
                score += 10
            elif lead.temperature == models.LeadStatus.WARM:
                score += 5

            if score > 0:
                matches.append(
                    {
                        "lead_id": lead.id,
                        "name": lead.name,
                        "email": lead.email,
                        "phone": lead.phone,
                        "status": lead.status,
                        "temperature": lead.temperature,
                        "qualification_score": lead.qualification_score,
                        "match_score": min(score, 100),
                        "match_reasons": reasons,
                    }
                )

        matches.sort(key=lambda x: x["match_score"], reverse=True)
        return matches[:10]

    def _ask_groq(self, instruction: str, payload: Dict[str, Any]) -> str:
        if not self._groq_enabled or not self._groq_client:
            return ""
        prompt = (
            f"{instruction}\n\n"
            "Input JSON:\n"
            f"{json.dumps(payload, ensure_ascii=True)}\n\n"
            "Return plain text only."
        )
        try:
            response = self._groq_client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=250,
            )
            return (response.choices[0].message.content or "").strip()
        except Exception as exc:
            LOGGER.warning("Groq insights generation failed: %s", exc)
            return ""

    def _load_properties(self) -> List[Dict[str, Any]]:
        data_path = Path(__file__).resolve().parents[1] / "data" / "properties.json"
        with open(data_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _get_property_by_id(self, property_id: int) -> Optional[Dict[str, Any]]:
        for prop in self._load_properties():
            if int(prop.get("id")) == int(property_id):
                return prop
        return None

    @staticmethod
    def _coerce_list(raw_value: Any) -> List[str]:
        if raw_value is None:
            return []
        if isinstance(raw_value, list):
            return [str(v) for v in raw_value if v]
        text = str(raw_value).strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(v) for v in parsed if v]
        except Exception:
            pass
        return [p.strip() for p in text.split(",") if p.strip()]
