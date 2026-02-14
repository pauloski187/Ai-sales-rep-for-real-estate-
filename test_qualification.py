"""Test lead qualification system."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.agents.lead_qualifier import LeadQualifier


def test_qualification():
    qualifier = LeadQualifier()

    test_leads = [
        {
            "name": "Hot Lead",
            "email": "investor@company.com",
            "phone": "+234 803 123 4567",
            "budget_min": 50000000,
            "timeline": "ASAP, need to move this month",
            "preferred_neighborhoods": "Victoria Island",
            "bedrooms": 3,
            "notes": "Pre-approved by GTBank, cash buyer",
        },
        {
            "name": "Warm Lead",
            "email": "buyer@gmail.com",
            "budget_min": 8000000,
            "timeline": "Looking to move in 2-3 months",
            "preferred_neighborhoods": "Lekki",
        },
        {
            "name": "Cold Lead",
            "email": "browsing@yahoo.com",
            "notes": "Just looking around",
        },
    ]

    for lead in test_leads:
        print(f"\n{'=' * 60}")
        print(f"Testing: {lead['name']}")
        print(f"{'=' * 60}")

        score = qualifier.calculate_lead_score(lead)
        temp = qualifier.classify_temperature(score)
        status = qualifier.get_qualification_status(lead)
        missing = qualifier.identify_missing_info(lead)

        print(f"Score: {score}/100")
        print(f"Temperature: {temp.upper()} 🔥" if temp == "hot" else f"Temperature: {temp.upper()}")
        print(f"Qualification: {status}")
        print(f"Missing info: {missing}")

        if missing:
            questions = qualifier.generate_qualifying_questions(missing)
            print(f"\nQuestions to ask:\n{questions}")


if __name__ == "__main__":
    test_qualification()
