from __future__ import annotations

from datetime import datetime

from sqlalchemy import func

from backend.database import models
from backend.database.connection import DEFAULT_DEMO_TAG, DEMO_LEAD_TEMPLATES, SessionLocal, init_db


def main() -> None:
    init_db()

    with SessionLocal() as db:
        # Delete previous demo rows first (including dependent rows to satisfy FK constraints).
        demo_ids = [
            row.id
            for row in db.query(models.Lead.id)
            .filter(models.Lead.source_identifier.like("demo_usa_dayinlife_%"))
            .all()
        ]
        if demo_ids:
            db.query(models.ConversationMessage).filter(models.ConversationMessage.lead_id.in_(demo_ids)).delete(
                synchronize_session=False
            )
            db.query(models.FollowUp).filter(models.FollowUp.lead_id.in_(demo_ids)).delete(synchronize_session=False)
            db.query(models.Appointment).filter(models.Appointment.lead_id.in_(demo_ids)).delete(
                synchronize_session=False
            )
            db.query(models.AIAction).filter(models.AIAction.lead_id.in_(demo_ids)).delete(synchronize_session=False)
            db.query(models.Conversation).filter(models.Conversation.lead_id.in_(demo_ids)).delete(
                synchronize_session=False
            )
            db.query(models.Lead).filter(models.Lead.id.in_(demo_ids)).delete(synchronize_session=False)

        for idx, (name, email, phone, status) in enumerate(DEMO_LEAD_TEMPLATES, start=1):
            db.add(
                models.Lead(
                    name=name,
                    email=email,
                    phone=phone,
                    budget_min=250000,
                    budget_max=650000,
                    bedrooms=3,
                    timeline="30-60 days",
                    pre_approved=True,
                    preferred_neighborhoods='["Austin"]',
                    must_have_features="3 bed, parking",
                    lead_score=0,
                    source="website",
                    source_channel="website",
                    source_identifier=f"{DEFAULT_DEMO_TAG}:{idx}",
                    status=status,
                    temperature=models.LeadTemperature.COLD,
                    qualification_status="unqualified",
                    current_stage="new",
                    notes="Manually seeded demo lead",
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                )
            )

        db.commit()

        count = (
            db.query(func.count(models.Lead.id))
            .filter(models.Lead.source_identifier.like("demo_usa_dayinlife_%"))
            .scalar()
            or 0
        )
        print(f"Seeded demo leads: {count}")


if __name__ == "__main__":
    main()
