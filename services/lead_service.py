from groq import Groq
from backend.config import get_settings
import json
from typing import Dict, List, Optional
import logging
import re

# Set up logging
logger = logging.getLogger(__name__)

class LeadExtractor:
    """
    Service to extract structured lead information from natural conversations.
    Uses Groq LLM to parse text and categorize leads based on their readiness.
    """
    
    def __init__(self):
        """
        Initialize the Groq client with settings from the configuration.
        """
        settings = get_settings()
        self.client = Groq(api_key=settings.groq_api_key)
    
    def extract_lead_info(self, conversation_history: List[Dict]) -> Dict:
        """
        Extract structured lead data from conversation messages.
        
        Args:
            conversation_history: List of message dicts (e.g., [{"role": "user", "content": "..."}])
            
        Returns:
            Dict containing extracted lead fields. Returns empty dict if extraction fails.
        """
        try:
            # 1. Format conversation_history into readable text
            formatted_conversation = ""
            for msg in conversation_history:
                role = "User" if msg.get("role") == "user" else "Assistant"
                content = msg.get("content", "")
                formatted_conversation += f"{role}: {content}\n"
            
            # 2. Define the extraction prompt
            extraction_prompt = f"""You are a lead extraction assistant for a real estate company. Your job is to analyze conversations and extract structured information about potential home buyers.
            
Analyze this conversation carefully:

{formatted_conversation}

Extract the following information if mentioned (use null for any field not mentioned):

CONTACT INFORMATION:
- name: Person's full name (First Last)
- email: Email address
- phone: Phone number in format XXX-XXX-XXXX

PROPERTY PREFERENCES:
- budget_min: Minimum budget as integer (no $ or commas) - extract from phrases like "under $500k" → budget_max=500000
- budget_max: Maximum budget as integer (no $ or commas)
- bedrooms: Number of bedrooms as integer (3, 4, etc.)
- bathrooms: Number of bathrooms as float (can be 2.5, 3.5, etc.)
- preferred_neighborhoods: Array of neighborhood names mentioned (e.g. ["Central Austin", "East Austin"])
- must_have_features: Array of required features (e.g. ["pool", "garage", "backyard", "updated kitchen", "hardwood floors"])

TIMELINE (choose the most accurate):
- timeline: Extract timeline and map to one of these EXACT values:
  * "ready now" - if they say: ASAP, immediately, ready to buy now, looking this week/month, urgent
  * "1-3 months" - if they say: soon, next few months, within 3 months, spring/summer (if current season)
  * "3-6 months" - if they say: this year, in a few months, 3-6 months, later this year
  * "6-12 months" - if they say: next year, 6+ months, maybe next year
  * "just browsing" - if they say: just looking, not sure when, exploring options, no rush, maybe someday

CRITICAL EXTRACTION RULES:
1. Only extract information that is EXPLICITLY mentioned
2. Do not infer or guess information
3. If user says "under $500k", that's budget_max=500000, budget_min=null
4. If user says "$400k-$600k", that's budget_min=400000, budget_max=600000
5. Extract ALL features mentioned (pool, garage, yard, kitchen, etc.)
6. Use null (not empty string) for missing fields

Return ONLY valid JSON. No explanation, no markdown, no code blocks, just the raw JSON object.

Example 1:
Input: "Hi, I'm Sarah Johnson, sarah@email.com. Looking for 3-bed under $500k. Need to move next month."
Output:
{{
  "name": "Sarah Johnson",
  "email": "sarah@email.com",
  "phone": null,
  "budget_min": null,
  "budget_max": 500000,
  "bedrooms": 3,
  "bathrooms": null,
  "preferred_neighborhoods": null,
  "must_have_features": null,
  "timeline": "ready now"
}}

Example 2:
Input: "I need a house with a pool and garage. Budget around $600k. Planning to buy in 4 months."
Output:
{{
  "name": null,
  "email": null,
  "phone": null,
  "budget_min": null,
  "budget_max": 600000,
  "bedrooms": null,
  "bathrooms": null,
  "preferred_neighborhoods": null,
  "must_have_features": ["pool", "garage"],
  "timeline": "3-6 months"
}}

Now extract from the conversation above:
"""

            # 3. Call Groq API
            response = self.client.chat.completions.create(
                model="llama-3.1-8b-instant",
                messages=[{"role": "user", "content": extraction_prompt}],
                temperature=0.2,
                max_tokens=1024
            )
            
            content = response.choices[0].message.content
            
            # 4. Parse JSON response
            # Clean markdown code blocks if present
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()
            
            parsed_data = json.loads(content)
            return parsed_data
            
        except Exception as e:
            logger.error(f"Error in lead extraction: {str(e)}")
            return {}

    def score_lead(self, lead_data: Dict) -> str:
        """
        Score lead as "hot", "warm", or "cold" based on extracted information.
        
        Scoring logic:
        - HOT: Ready now/1-3 months AND has budget AND has contact info (email/phone).
        - WARM: 3-6 months OR (budget + contact but longer timeline) OR (timeline 1-3 but missing budget/contact).
        - COLD: Just browsing/6-12 months OR minimal fields OR no contact info.
        """
        timeline = lead_data.get("timeline")
        has_budget = lead_data.get("budget_min") is not None or lead_data.get("budget_max") is not None
        has_contact = lead_data.get("email") is not None or lead_data.get("phone") is not None
        
        # Count filled fields
        filled_fields = sum(1 for v in lead_data.values() if v is not None)
        
        # HOT criteria
        if timeline in ["ready now", "1-3 months"] and has_budget and has_contact:
            return "hot"
        
        # WARM criteria
        elif (timeline == "3-6 months") or \
             (has_budget and has_contact) or \
             (timeline in ["ready now", "1-3 months"] and (has_budget or has_contact)) or \
             (filled_fields >= 3 and has_contact):
            return "warm"
        
        # Default cold
        return "cold"

    def extract_chat_qualification_fields(self, conversation_history: List[Dict]) -> Dict:
        """
        Lightweight regex-based extraction used in chat flow to avoid dropping
        leads when LLM extraction is unavailable/timed out.
        """
        text = "\n".join(
            str(m.get("content", ""))
            for m in (conversation_history or [])
            if isinstance(m, dict)
        )
        # Normalize emails with accidental spaces around '@' (e.g., "james @gmail.com").
        email_normalized_text = re.sub(r"\s*@\s*", "@", text)
        low = text.lower()

        email_match = re.search(
            r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
            email_normalized_text,
            re.I,
        )
        phone_match = re.search(r"(\+?\d[\d\-\s()]{7,}\d)", text)
        budget_match = None
        budget_patterns = [
            # "$500k", "$500,000", "usd 500000"
            r"(?:\$|usd)\s*(\d{2,3}(?:[,\s]?\d{3})+|\d{2,9})(?:\s*(k|m))?",
            # "budget 500k", "under 600000", "up to 750000"
            r"\b(?:budget|under|around|about|max(?:imum)?|up to|between)\b[\s:$]*"
            r"(\d{2,3}(?:[,\s]?\d{3})+|\d{2,9})(?:\s*(k|m))?",
            # Bare compact notation: "500k", "1.2m"
            r"\b(\d+(?:\.\d+)?)\s*(k|m)\b",
        ]
        for pat in budget_patterns:
            budget_match = re.search(pat, low, re.I)
            if budget_match:
                break

        timeline = None
        if re.search(r"\b(asap|immediately|ready now|this week|this month|urgent)\b", low):
            timeline = "ready now"
        elif re.search(r"\b(1[-\s]?2 months?|1[-\s]?3 months?|next few months?)\b", low):
            timeline = "1-3 months"
        elif re.search(r"\b(3[-\s]?6 months?|few months|later this year)\b", low):
            timeline = "3-6 months"
        elif re.search(r"\b(6[-\s]?12 months?|next year|6\+ months?)\b", low):
            timeline = "6-12 months"
        elif re.search(r"\b(just browsing|exploring|no rush|not sure when)\b", low):
            timeline = "just browsing"

        pre_approved = None
        if re.search(r"\b(pre-?approved|pre approval|preapproved)\b", low):
            pre_approved = True
        elif re.search(r"\b(not pre-?approved|not yet approved|not approved)\b", low):
            pre_approved = False

        name = None
        for pat in [
            r"\bmy name is\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            r"\bi am\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            r"\bi'm\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        ]:
            m = re.search(pat, text)
            if m:
                name = m.group(1).strip()
                break

        budget_min = None
        budget_max = None
        if budget_match:
            raw_amount = (budget_match.group(1) or "").replace(",", "").replace(" ", "")
            suffix = (budget_match.group(2) or "").lower()
            num = float(raw_amount)
            if suffix == "k":
                num *= 1000
            elif suffix == "m":
                num *= 1000000
            # Guard against street numbers and tiny values being treated as budget.
            if num >= 50000:
                budget_max = int(num)

        return {
            "name": name,
            "email": (email_match.group(0).replace(" ", "") if email_match else None),
            "phone": phone_match.group(0).strip() if phone_match else None,
            "budget_min": budget_min,
            "budget_max": budget_max,
            "timeline": timeline,
            "pre_approved": pre_approved,
        }

    def get_missing_chat_qualification_fields(self, data: Dict) -> List[str]:
        required = ["name", "email", "phone", "budget_max", "timeline", "pre_approved"]
        return [f for f in required if data.get(f) in (None, "", [])]

    def build_chat_qualification_prompt(self, missing: List[str]) -> str:
        labels = {
            "name": "your full name",
            "email": "your email address",
            "phone": "your phone number",
            "budget_max": "your budget range",
            "timeline": "your buying timeline",
            "pre_approved": "whether you are pre-approved (yes/no)",
        }
        missing_labels = [labels[m] for m in missing if m in labels]
        if not missing_labels:
            return ""
        joined = ", ".join(missing_labels[:-1]) + (" and " + missing_labels[-1] if len(missing_labels) > 1 else missing_labels[0])
        return f"Before I shortlist homes, please share {joined}."
