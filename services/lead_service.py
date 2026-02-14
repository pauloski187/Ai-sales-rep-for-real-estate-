from groq import Groq
from backend.config import get_settings
import json
from typing import Dict, List, Optional
import logging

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
