from backend.utils.email_formatter import get_agent_signature


TEMPLATES = {
    "no_response_24h": lambda lead: f"""Hi {lead.name or 'there'},

I wanted to follow up on your inquiry about {lead.preferred_neighborhoods or 'properties in your area'}.

Are you still interested in scheduling a viewing? I have several time slots available this week.

{get_agent_signature()}""",
    "no_response_3days": lambda lead: f"""Hi {lead.name or 'there'},

Just checking in! I noticed you showed interest in our properties.

If now isn't the right time, no problem! Would you like me to keep you updated when new properties match your criteria?

{get_agent_signature()}""",
    "post_viewing_same_day": lambda lead: f"""Hi {lead.name or 'there'},

Thank you for viewing the property today! I hope you liked what you saw.

Do you have any questions? Would you like to schedule a second viewing or discuss next steps?

{get_agent_signature()}""",
    "decision_pending_3days": lambda lead: f"""Hi {lead.name or 'there'},

I wanted to check in after your viewing.

Have you had a chance to discuss with your family? I'm here to answer any questions or address any concerns.

{get_agent_signature()}""",
    "price_objection": lambda lead: f"""Hi {lead.name or 'there'},

I understand the price is a concern. Let me share some comparable properties in your budget range that might interest you.

I'm also happy to discuss payment plans or negotiate with the seller.

{get_agent_signature()}""",
}
