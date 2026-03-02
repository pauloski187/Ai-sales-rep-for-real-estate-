from __future__ import annotations

import json
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.database import models
from backend.database.connection import DEFAULT_DEMO_TAG, SessionLocal, init_db


def _thread(base_time: datetime, *entries: tuple[str, str, str, str]) -> list[dict]:
    out: list[dict] = []
    for idx, (role, sender, kind, content) in enumerate(entries):
        out.append(
            {
                "role": role,
                "sender": sender,
                "type": kind,
                "content": content,
                "timestamp": (base_time + timedelta(minutes=(idx * 7))).isoformat(),
            }
        )
    return out


def seed_demo_conversations(db: Session, *, demo_tag: str = DEFAULT_DEMO_TAG) -> int:
    demo_leads = (
        db.query(models.Lead)
        .filter(models.Lead.source_identifier.like(f"{demo_tag}:%"))
        .all()
    )
    if not demo_leads:
        return 0

    by_name = {lead.name: lead for lead in demo_leads}
    demo_ids = [lead.id for lead in demo_leads]
    db.query(models.ConversationMessage).filter(models.ConversationMessage.lead_id.in_(demo_ids)).delete(
        synchronize_session=False
    )
    db.query(models.Conversation).filter(models.Conversation.lead_id.in_(demo_ids)).delete(synchronize_session=False)

    now = datetime.utcnow()
    threads = {
        "Maya Thompson": _thread(
            now - timedelta(days=1, hours=4),
            ("lead", "lead", "chat", "Hi, is the Barton Creek home still available?"),
            ("assistant", "ai", "chat", "Yes, it is available. Would you like a private tour tomorrow at 2 PM?"),
            ("lead", "lead", "chat", "That works. Can my spouse join?"),
            ("assistant", "ai", "chat", "Absolutely. I have both of you down for tomorrow at 2 PM."),
        ),
        "James Reed": _thread(
            now - timedelta(hours=7),
            ("lead", "lead", "chat", "I'm on my way for the 10 AM viewing."),
            ("assistant", "ai", "chat", "Perfect. I'll meet you at 101 Maple Grove at 9:55 AM."),
            ("lead", "lead", "chat", "Great, parking available?"),
            ("assistant", "ai", "chat", "Yes, guest parking is right by the front gate."),
        ),
        "Liam Carter": _thread(
            now - timedelta(days=2, hours=3),
            ("lead", "lead", "email", "We can only tour next week due to travel."),
            ("assistant", "ai", "email", "No problem. I can reserve next Tuesday at 1 PM for you."),
            ("lead", "lead", "email", "Please lock that in."),
            ("assistant", "ai", "email", "Booked. I'll send you a reminder 24 hours before."),
        ),
        "Olivia Bennett": _thread(
            now - timedelta(days=1, hours=1),
            ("lead", "lead", "chat", "Can we stay under $680k and still get 3 bedrooms?"),
            ("assistant", "ai", "chat", "Yes. I shortlisted two properties with 3 beds in your range."),
            ("lead", "lead", "chat", "Send me the one closest to downtown."),
        ),
        "Emma Brooks": _thread(
            now - timedelta(days=3),
            ("lead", "lead", "chat", "I need good schools and a quiet street."),
            ("assistant", "ai", "chat", "Understood. Cedar Park and Leander fit that requirement well."),
            ("lead", "lead", "chat", "Let's see Cedar Park first."),
        ),
        "Ethan Ross": _thread(
            now - timedelta(days=4, hours=2),
            ("lead", "lead", "email", "Are there seller credits available?"),
            ("assistant", "ai", "email", "On one listing, yes. We can negotiate up to 2% credit."),
            ("lead", "lead", "email", "That sounds promising."),
        ),
        "Sophia Clark": _thread(
            now - timedelta(hours=18),
            ("lead", "lead", "chat", "Could you share weekend slots?"),
            ("assistant", "ai", "chat", "I have Saturday 11 AM and Sunday 1 PM open."),
            ("lead", "lead", "chat", "Sunday 1 PM please."),
            ("assistant", "ai", "chat", "Booked. You will receive the confirmation shortly."),
        ),
    }

    created_threads = 0
    for lead_name, messages in threads.items():
        lead = by_name.get(lead_name)
        if lead is None:
            continue

        last_message = messages[-1] if messages else {}
        updated_at = datetime.fromisoformat(last_message.get("timestamp")) if last_message else now

        db.add(
            models.Conversation(
                session_id=f"demo-session-{lead.id}",
                lead_id=lead.id,
                role=last_message.get("role"),
                message=last_message.get("content", ""),
                messages=json.dumps(messages),
                created_at=updated_at - timedelta(minutes=15),
                updated_at=updated_at,
            )
        )

        for idx, msg in enumerate(messages, start=1):
            ts = datetime.fromisoformat(msg["timestamp"])
            db.add(
                models.ConversationMessage(
                    lead_id=lead.id,
                    type=msg.get("type", "chat"),
                    channel="email" if msg.get("type") == "email" else "website",
                    direction="inbound" if msg.get("sender") == "lead" else "outbound",
                    sender=msg.get("sender", "lead"),
                    subject="Property Inquiry" if msg.get("type") == "email" and idx == 1 else None,
                    content=msg.get("content", ""),
                    metadata_json=None,
                    created_at=ts,
                )
            )

        created_threads += 1

    db.commit()
    return created_threads


def main() -> None:
    init_db()
    with SessionLocal() as db:
        created = seed_demo_conversations(db)
        print(f"Seeded demo conversations: {created}")


if __name__ == "__main__":
    main()
