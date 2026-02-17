"""
Shared prompt fragments for website chat qualification flow.
"""

QUALIFICATION_FIELDS = [
    "name",
    "email",
    "phone",
    "budget",
    "timeline",
    "pre_approval",
]


def qualification_instruction() -> str:
    return (
        "Always qualify website leads by collecting: "
        "name, email, phone, budget, timeline, and pre-approval status."
    )
