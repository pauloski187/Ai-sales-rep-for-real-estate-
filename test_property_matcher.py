"""Test property matching and objection handling."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.services.property_matcher import PropertyMatcher


def test_objection_detection():
    matcher = PropertyMatcher()

    test_emails = [
        "This property is too expensive for my budget",
        "I prefer something in a different area, this location is too far",
        "The apartment is too small, I need more bedrooms",
        "I'm not ready to buy right now, maybe next year",
    ]

    print("=" * 60)
    print("OBJECTION DETECTION TEST")
    print("=" * 60)

    for email in test_emails:
        objection = matcher.detect_objection(email)
        print(f"\nEmail: {email}")
        if objection:
            print(f"Objection: {objection['type']}")
            print(f"Severity: {objection['severity']}")
            print(f"Details: {objection['details']}")
        else:
            print("No objection detected")


def test_alternatives():
    matcher = PropertyMatcher()

    print("\n" + "=" * 60)
    print("ALTERNATIVE SUGGESTIONS TEST")
    print("=" * 60)

    alternatives = matcher.find_alternatives(
        lead_budget=5000000,
        current_location="Victoria Island",
        objection_type="price_too_high",
        bedrooms=2,
    )

    print("\nPrice Objection - Budget ₦5M, Current: VI")
    if not alternatives:
        print("No alternatives for this budget.")
    for alt in alternatives:
        if "neighborhood" in alt:
            print(f"\n• {alt['neighborhood']}: {alt['price_range']}")
            print(f"  {alt['description']}")
            print(f"  Reason: {alt['reason']}")
        else:
            print(f"\n• {alt}")


def test_suggestion_email():
    matcher = PropertyMatcher()

    print("\n" + "=" * 60)
    print("SUGGESTION EMAIL GENERATION TEST")
    print("=" * 60)

    objection = {
        "type": "price_too_high",
        "details": "Budget concern",
        "severity": "high",
    }

    alternatives = matcher.find_alternatives(
        lead_budget=60000000,
        current_location="Victoria Island",
        objection_type="price_too_high",
    )

    email = matcher.generate_suggestion_email(
        lead_name="Sarah",
        objection=objection,
        alternatives=alternatives,
    )

    print(f"\n{email}")


if __name__ == "__main__":
    test_objection_detection()
    test_alternatives()
    test_suggestion_email()
