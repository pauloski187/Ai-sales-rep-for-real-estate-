from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from backend.database import models
from backend.database.connection import DEFAULT_DEMO_TAG, SessionLocal, init_db


def seed_demo_followups(db: Session, *, demo_tag: str = DEFAULT_DEMO_TAG) -> int:
    demo_leads = (
        db.query(models.Lead)
        .filter(models.Lead.source_identifier.like(f"{demo_tag}:%"))
        .all()
    )
    if not demo_leads:
        return 0

    by_name = {lead.name: lead for lead in demo_leads}
    demo_ids = [lead.id for lead in demo_leads]
    db.query(models.FollowUp).filter(models.FollowUp.lead_id.in_(demo_ids)).delete(synchronize_session=False)

    now = datetime.utcnow()
    overdue_time = now - timedelta(days=2, hours=3)
    due_today_time = now.replace(hour=16, minute=30, second=0, microsecond=0)
    upcoming_time = now + timedelta(days=2, hours=1)

    plan = [
        (
            "Noah Hayes",
            models.FollowUpType.NO_RESPONSE.value,
            models.FollowUpStage.CONTACTED.value,
            overdue_time,
            "pending",
            "check_in",
        ),
        (
            "Maya Thompson",
            models.FollowUpType.POST_VIEWING.value,
            models.FollowUpStage.VIEWING_SCHEDULED.value,
            due_today_time,
            "pending",
            "post_viewing",
        ),
        (
            "Liam Carter",
            models.FollowUpType.DECISION_PENDING.value,
            models.FollowUpStage.CONTACTED.value,
            upcoming_time,
            "pending",
            "decision_prompt",
        ),
    ]

    created = 0
    for lead_name, follow_up_type, stage, scheduled_at, status, template in plan:
        lead = by_name.get(lead_name)
        if lead is None:
            continue
        db.add(
            models.FollowUp(
                lead_id=lead.id,
                follow_up_type=follow_up_type,
                stage=stage,
                status=status,
                scheduled_at=scheduled_at,
                sent_at=None,
                message_template=template,
                metadata_json='{"demo": true}',
                created_at=now,
                updated_at=now,
            )
        )
        created += 1

    db.commit()
    return created


def main() -> None:
    init_db()
    with SessionLocal() as db:
        created = seed_demo_followups(db)
        print(f"Seeded demo follow-ups: {created}")


if __name__ == "__main__":
    main()
