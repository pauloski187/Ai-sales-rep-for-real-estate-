from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from backend.database import models
from backend.database.connection import DEFAULT_DEMO_TAG, SessionLocal, init_db


def _normalize_datetime(dt: datetime) -> datetime:
    return dt.replace(second=0, microsecond=0)


def seed_demo_appointments(db: Session, *, demo_tag: str = DEFAULT_DEMO_TAG) -> int:
    demo_leads = (
        db.query(models.Lead)
        .filter(models.Lead.source_identifier.like(f"{demo_tag}:%"))
        .all()
    )
    if not demo_leads:
        return 0

    by_name = {lead.name: lead for lead in demo_leads}
    demo_ids = [lead.id for lead in demo_leads]
    db.query(models.Appointment).filter(models.Appointment.lead_id.in_(demo_ids)).delete(synchronize_session=False)

    now = datetime.utcnow()
    today_10 = _normalize_datetime(now.replace(hour=10, minute=0))
    tomorrow_14 = _normalize_datetime((now + timedelta(days=1)).replace(hour=14, minute=0))
    in_three_days_11 = _normalize_datetime((now + timedelta(days=3)).replace(hour=11, minute=30))
    in_five_days_16 = _normalize_datetime((now + timedelta(days=5)).replace(hour=16, minute=0))
    next_week_13 = _normalize_datetime((now + timedelta(days=8)).replace(hour=13, minute=0))

    plan = [
        ("James Reed", "101 Maple Grove, Austin, TX", today_10),
        ("Maya Thompson", "22 Barton Creek Ave, Austin, TX", tomorrow_14),
        ("Olivia Bennett", "700 Greenbelt Dr, Austin, TX", in_three_days_11),
        ("Emma Brooks", "155 South Lamar Blvd, Austin, TX", in_five_days_16),
        ("Liam Carter", "93 Cedar Ridge, Round Rock, TX", next_week_13),
    ]

    columns = {col["name"] for col in inspect(db.get_bind()).get_columns("appointments")}
    created = 0
    for lead_name, address, scheduled_time in plan:
        lead = by_name.get(lead_name)
        if lead is None:
            continue
        values: dict[str, object] = {
            "lead_id": lead.id,
            "property_address": address,
            "created_at": now,
            "status": "scheduled",
        }
        if "property_id" in columns:
            values["property_id"] = f"demo-property-{lead.id}"
        if "scheduled_time" in columns:
            values["scheduled_time"] = scheduled_time
        if "scheduled_datetime" in columns:
            values["scheduled_datetime"] = scheduled_time
        if "reminder_24h" in columns:
            values["reminder_24h"] = True
        if "reminder_1h" in columns:
            values["reminder_1h"] = True
        if "notes" in columns:
            values["notes"] = "Auto-seeded demo appointment"

        col_sql = ", ".join(f'"{col}"' for col in values)
        val_sql = ", ".join(f":{col}" for col in values)
        db.execute(text(f'INSERT INTO "appointments" ({col_sql}) VALUES ({val_sql})'), values)
        created += 1

    db.commit()
    return created


def main() -> None:
    init_db()
    with SessionLocal() as db:
        created = seed_demo_appointments(db)
        print(f"Seeded demo appointments: {created}")


if __name__ == "__main__":
    main()
