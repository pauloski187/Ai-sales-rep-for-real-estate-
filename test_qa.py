import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.agents.property_qa import PropertyQAAgent


def test_qa():
    agent = PropertyQAAgent()

    test_emails = [
        "Is the property still available? What's the price?",
        "Do you accept installment payments? What's your commission?",
        "Tell me about the Victoria Island neighborhood",
    ]

    for email in test_emails:
        print(f"\nEmail: {email}")
        response = agent.generate_qa_response(email, {"budget_min": 7000000})
        print(f"Response:\n{response}\n")
        print("-" * 60)


if __name__ == "__main__":
    test_qa()
