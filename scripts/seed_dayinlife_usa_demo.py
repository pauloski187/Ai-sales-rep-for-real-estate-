#!/usr/bin/env python3
"""
Seed a realistic USA "day in the life" demo dataset for RealtyFlow AI.

Story context:
- Agent: Jessica Parker (Austin, TX)
- Week: Feb 10 - Feb 17, 2026
- Demonstrates full pipeline from inquiry to closing, including follow-ups and AI actions.

Usage:
  cd realty-flow-ai/backend
  python3 scripts/seed_dayinlife_usa_demo.py
  python3 scripts/seed_dayinlife_usa_demo.py --no-reset
"""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
import sys
from typing import Dict, List, Tuple

from sqlalchemy import MetaData, Table, func, inspect, text

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.database.connection import SessionLocal
from backend.database import models

LOGGER = logging.getLogger("seed_dayinlife_usa_demo")
logging.basicConfig(level=logging.INFO, format="%(levelname)s:%(name)s:%(message)s")

DEMO_TAG = "demo_usa_dayinlife_2026w07"
DEMO_NOW = datetime(2026, 2, 17, 12, 0, 0)  # fixed "story now" for consistent demo output
QUAL_FULLY = getattr(models, "QualificationStatus", None)
QUAL_FULLY_VALUE = (
    QUAL_FULLY.FULLY_QUALIFIED.value
    if QUAL_FULLY is not None
    else "fully_qualified"
)
QUAL_PARTIAL_VALUE = (
    QUAL_FULLY.PARTIALLY_QUALIFIED.value
    if QUAL_FULLY is not None
    else "partially_qualified"
)
QUAL_UNQUAL_VALUE = (
    QUAL_FULLY.UNQUALIFIED.value
    if QUAL_FULLY is not None
    else "unqualified"
)


def dt(y: int, m: int, d: int, hh: int = 0, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, 0)


# story_stage -> DB enum-compatible stage
STORY_TO_DB_STAGE = {
    "new_inquiry": models.FollowUpStage.NEW_INQUIRY.value,
    "qualified": models.FollowUpStage.CONTACTED.value,
    "viewing_scheduled": models.FollowUpStage.VIEWING_SCHEDULED.value,
    "viewing_completed": models.FollowUpStage.VIEWED.value,
    "offer_made": models.FollowUpStage.NEGOTIATION.value,
    "under_contract": models.FollowUpStage.NEGOTIATION.value,
    "closed_won": models.FollowUpStage.CLOSED_WON.value,
    "nurturing": models.FollowUpStage.COLD.value,
    "lost": models.FollowUpStage.CLOSED_LOST.value,
}


LEADS_DATA: List[Dict] = [
    # Closed Won (success story #1)
    dict(
        key="michael_lisa_chen",
        name="Michael & Lisa Chen",
        email="chen.family.demo@gmail.com",
        phone="(408) 555-2847",
        budget_min=850000,
        budget_max=1000000,
        bedrooms=4,
        bathrooms=3.0,
        preferred_neighborhoods="Westlake, Tarrytown",
        timeline="immediate",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="closed_won",
        qualification_score=98,
        created_at=dt(2026, 2, 10, 9, 30),
        last_contact_at=dt(2026, 2, 14, 18, 30),
        notes=(
            "Tech executives relocating from SF. Viewed 3 properties, made offer at $875K, "
            "accepted quickly. Success story: fast close."
        ),
    ),
    # Under Contract (success story #2)
    dict(
        key="sarah_martinez",
        name="Sarah Martinez",
        email="sarah.martinez.demo@gmail.com",
        phone="(210) 555-8934",
        budget_min=300000,
        budget_max=375000,
        bedrooms=2,
        bathrooms=2.0,
        preferred_neighborhoods="East Austin, Mueller",
        timeline="1 month",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="under_contract",
        qualification_score=92,
        created_at=dt(2026, 2, 1, 14, 20),
        last_contact_at=dt(2026, 2, 14, 13, 0),
        notes=(
            "First-time buyer using VA loan. Needed guidance and multiple touchpoints. "
            "Offer accepted on townhome; closing scheduled Feb 28."
        ),
    ),
    # Offer Made
    dict(
        key="david_emily_rodriguez",
        name="David & Emily Rodriguez",
        email="rodriguez.atx.demo@gmail.com",
        phone="(512) 555-4521",
        budget_min=550000,
        budget_max=700000,
        bedrooms=4,
        bathrooms=2.5,
        preferred_neighborhoods="Circle C, Sunset Valley",
        timeline="2 months",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="offer_made",
        qualification_score=89,
        created_at=dt(2026, 2, 8, 11, 45),
        last_contact_at=dt(2026, 2, 16, 11, 0),
        notes="Growing family. Offer submitted at $625K, waiting on seller counter.",
    ),
    # Viewing Completed (active pipeline)
    dict(
        key="robert_amanda_williams",
        name="Robert & Amanda Williams",
        email="williams.house.demo@outlook.com",
        phone="(512) 555-7823",
        budget_min=600000,
        budget_max=750000,
        bedrooms=4,
        bathrooms=3.0,
        preferred_neighborhoods="Steiner Ranch, Lake Travis",
        timeline="3 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="viewing_completed",
        qualification_score=78,
        created_at=dt(2026, 2, 8, 16, 10),
        last_contact_at=dt(2026, 2, 16, 9, 0),
        notes="Viewed 5 homes. Wants newer/modern finish. Scheduling second round.",
    ),
    # Viewing Scheduled (weekend warrior)
    dict(
        key="jennifer_thompson",
        name="Jennifer Thompson",
        email="jthompson.relocate.demo@gmail.com",
        phone="(303) 555-9821",
        budget_min=400000,
        budget_max=525000,
        bedrooms=3,
        bathrooms=2.0,
        preferred_neighborhoods="Hyde Park, North Loop",
        timeline="1 month",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.WEBSITE.value,
        story_stage="viewing_scheduled",
        qualification_score=90,
        created_at=dt(2026, 2, 15, 19, 30),
        last_contact_at=dt(2026, 2, 17, 9, 0),
        notes="Relocating from Denver for new job. Urgent timeline; high intent.",
    ),
    # Qualified
    dict(
        key="brian_jackson",
        name="Brian Jackson",
        email="bjackson.homes.demo@gmail.com",
        phone="(512) 555-3347",
        budget_min=275000,
        budget_max=350000,
        bedrooms=2,
        bathrooms=2.0,
        preferred_neighborhoods="Pflugerville, Round Rock",
        timeline="2 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="qualified",
        qualification_score=72,
        created_at=dt(2026, 2, 14, 10, 15),
        last_contact_at=dt(2026, 2, 16, 14, 30),
        notes="First-time buyer, pre-approved, ready for shortlist and tours.",
    ),
    # New inquiries (last 24h)
    dict(
        key="sophia_anderson",
        name="Sophia Anderson",
        email="sophia.anderson.demo@gmail.com",
        phone="(512) 555-8812",
        budget_min=450000,
        budget_max=600000,
        bedrooms=3,
        bathrooms=2.5,
        preferred_neighborhoods="Bouldin Creek, Travis Heights",
        timeline="6 weeks",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="new_inquiry",
        qualification_score=85,
        created_at=dt(2026, 2, 17, 13, 45),
        last_contact_at=dt(2026, 2, 17, 13, 50),
        notes="New Monday-style inquiry handled by AI in under 1 minute.",
    ),
    dict(
        key="olivia_brooks",
        name="Olivia Brooks",
        email="olivia.brooks.demo@gmail.com",
        phone="(737) 555-1102",
        budget_min=360000,
        budget_max=450000,
        bedrooms=3,
        bathrooms=2.0,
        preferred_neighborhoods="South Lamar, Zilker",
        timeline="2 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.WEBSITE.value,
        story_stage="new_inquiry",
        qualification_score=68,
        created_at=dt(2026, 2, 16, 11, 20),
        last_contact_at=dt(2026, 2, 16, 11, 25),
        notes="Weekend inquiry through website widget.",
    ),
    dict(
        key="ethan_cole",
        name="Ethan Cole",
        email="ethan.cole.demo@gmail.com",
        phone="(512) 555-2190",
        budget_min=500000,
        budget_max=650000,
        bedrooms=3,
        bathrooms=2.5,
        preferred_neighborhoods="Mueller, Windsor Park",
        timeline="1-2 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.WEBSITE.value,
        story_stage="new_inquiry",
        qualification_score=74,
        created_at=dt(2026, 2, 16, 18, 5),
        last_contact_at=dt(2026, 2, 16, 18, 12),
        notes="Weekend inquiry asking for walkable neighborhood options.",
    ),
    # Qualified
    dict(
        key="marcus_reed",
        name="Marcus Reed",
        email="marcus.reed.demo@gmail.com",
        phone="(512) 555-6401",
        budget_min=420000,
        budget_max=520000,
        bedrooms=3,
        bathrooms=2.0,
        preferred_neighborhoods="Cedar Park, Leander",
        timeline="3 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="qualified",
        qualification_score=70,
        created_at=dt(2026, 2, 12, 9, 10),
        last_contact_at=dt(2026, 2, 16, 10, 5),
        notes="Qualified, requested school district info before tours.",
    ),
    dict(
        key="priya_nair",
        name="Priya Nair",
        email="priya.nair.demo@gmail.com",
        phone="(737) 555-7309",
        budget_min=310000,
        budget_max=390000,
        bedrooms=2,
        bathrooms=2.0,
        preferred_neighborhoods="Domain, North Austin",
        timeline="2 months",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="qualified",
        qualification_score=75,
        created_at=dt(2026, 2, 13, 15, 40),
        last_contact_at=dt(2026, 2, 16, 16, 0),
        notes="Remote worker; wants modern condo with low HOA fees.",
    ),
    # Viewing scheduled
    dict(
        key="noah_bennett",
        name="Noah Bennett",
        email="noah.bennett.demo@gmail.com",
        phone="(512) 555-5490",
        budget_min=620000,
        budget_max=780000,
        bedrooms=4,
        bathrooms=3.0,
        preferred_neighborhoods="West Austin, Bee Cave",
        timeline="1 month",
        temperature=models.LeadStatus.WARM.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="viewing_scheduled",
        qualification_score=82,
        created_at=dt(2026, 2, 11, 10, 30),
        last_contact_at=dt(2026, 2, 17, 8, 30),
        notes="Corporate relocation package approved; tours booked for this week.",
    ),
    # Viewing completed
    dict(
        key="chloe_nguyen",
        name="Chloe Nguyen",
        email="chloe.nguyen.demo@gmail.com",
        phone="(512) 555-9981",
        budget_min=280000,
        budget_max=340000,
        bedrooms=2,
        bathrooms=2.0,
        preferred_neighborhoods="South Congress, St. Elmo",
        timeline="2-3 months",
        temperature=models.LeadStatus.COLD.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="viewing_completed",
        qualification_score=60,
        created_at=dt(2026, 2, 10, 12, 10),
        last_contact_at=dt(2026, 2, 15, 13, 30),
        notes="Completed viewing but paused decision pending job confirmation.",
    ),
    # Offer made
    dict(
        key="angela_foster",
        name="Angela Foster",
        email="angela.foster.demo@gmail.com",
        phone="(512) 555-4375",
        budget_min=700000,
        budget_max=900000,
        bedrooms=4,
        bathrooms=3.5,
        preferred_neighborhoods="Tarrytown, Clarksville",
        timeline="immediate",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="offer_made",
        qualification_score=91,
        created_at=dt(2026, 2, 9, 17, 20),
        last_contact_at=dt(2026, 2, 17, 11, 10),
        notes="Offer submitted after second viewing; awaiting counter terms.",
    ),
    # Under contract
    dict(
        key="kevin_patel",
        name="Kevin Patel",
        email="kevin.patel.demo@gmail.com",
        phone="(737) 555-2280",
        budget_min=480000,
        budget_max=620000,
        bedrooms=3,
        bathrooms=2.5,
        preferred_neighborhoods="Mueller, Brentwood",
        timeline="1 month",
        temperature=models.LeadStatus.HOT.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="under_contract",
        qualification_score=88,
        created_at=dt(2026, 2, 7, 10, 0),
        last_contact_at=dt(2026, 2, 16, 16, 45),
        notes="Under contract; inspection and financing milestones in progress.",
    ),
    # Nurturing
    dict(
        key="david_kim",
        name="David Kim",
        email="david.kim.demo@gmail.com",
        phone="(737) 555-4429",
        budget_min=350000,
        budget_max=475000,
        bedrooms=3,
        bathrooms=2.0,
        preferred_neighborhoods="Domain, Arboretum",
        timeline="6 months",
        temperature=models.LeadStatus.COLD.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="nurturing",
        qualification_score=48,
        created_at=dt(2026, 2, 1, 9, 20),
        last_contact_at=dt(2026, 2, 17, 8, 0),
        notes="Long timeline buyer receiving nurture sequence and market updates.",
    ),
    dict(
        key="emily_ross",
        name="Emily Ross",
        email="emily.ross.demo@gmail.com",
        phone="(512) 555-7812",
        budget_min=260000,
        budget_max=320000,
        bedrooms=2,
        bathrooms=1.5,
        preferred_neighborhoods="Round Rock, Hutto",
        timeline="8 months",
        temperature=models.LeadStatus.COLD.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="nurturing",
        qualification_score=44,
        created_at=dt(2026, 2, 3, 11, 5),
        last_contact_at=dt(2026, 2, 16, 9, 45),
        notes="Exploratory buyer. Wants monthly inventory + price trend updates.",
    ),
    # Lost
    dict(
        key="christopher_adams",
        name="Christopher Adams",
        email="christopher.adams.demo@yahoo.com",
        phone="(512) 555-9934",
        budget_min=400000,
        budget_max=550000,
        bedrooms=3,
        bathrooms=2.0,
        preferred_neighborhoods="South Lamar, Zilker",
        timeline="2 months",
        temperature=models.LeadStatus.COLD.value,
        source_channel=models.SourceChannelEnum.GMAIL.value,
        story_stage="lost",
        qualification_score=65,
        created_at=dt(2026, 2, 5, 11, 30),
        last_contact_at=dt(2026, 2, 15, 9, 0),
        notes="No engagement after 3 follow-ups; marked lost.",
    ),
]


APPOINTMENTS_DATA: List[Dict] = [
    # Completed (past week)
    dict(key="michael_lisa_chen", property_address="123 Lake View Dr, Westlake, Austin TX", when=dt(2026, 2, 11, 14, 0), status="completed"),
    dict(key="sarah_martinez", property_address="809 Maple Terrace, Mueller, Austin TX", when=dt(2026, 2, 5, 11, 30), status="completed"),
    dict(key="robert_amanda_williams", property_address="17 Canyon Ridge, Steiner Ranch, Austin TX", when=dt(2026, 2, 12, 13, 30), status="completed"),
    dict(key="chloe_nguyen", property_address="450 S Congress Ave #24, Austin TX", when=dt(2026, 2, 13, 10, 0), status="completed"),
    # Today's appointments (Feb 17)
    dict(key="robert_amanda_williams", property_address="Virtual strategy call - 2nd round shortlist", when=dt(2026, 2, 17, 15, 0), status="scheduled"),
    dict(key="angela_foster", property_address="Offer negotiation call", when=dt(2026, 2, 17, 16, 30), status="scheduled"),
    # Upcoming (next 3 days)
    dict(key="jennifer_thompson", property_address="Hyde Park tour set - 3 homes", when=dt(2026, 2, 18, 10, 0), status="scheduled"),
    dict(key="jennifer_thompson", property_address="North Loop follow-up tour", when=dt(2026, 2, 18, 14, 0), status="scheduled"),
    dict(key="noah_bennett", property_address="Bee Cave luxury home tour", when=dt(2026, 2, 19, 11, 0), status="scheduled"),
    dict(key="brian_jackson", property_address="Round Rock starter homes tour", when=dt(2026, 2, 19, 15, 30), status="scheduled"),
    # Cancelled examples
    dict(key="ethan_cole", property_address="Mueller evening tour", when=dt(2026, 2, 16, 19, 0), status="cancelled"),
    dict(key="olivia_brooks", property_address="South Lamar condo visit", when=dt(2026, 2, 17, 9, 0), status="cancelled"),
]


FOLLOW_UPS_DATA: List[Dict] = [
    # Overdue pending
    dict(key="robert_amanda_williams", stage="viewing_completed", follow_up_type="post_viewing", status="pending", scheduled_at=dt(2026, 2, 15, 10, 0), message_template="post_viewing_same_day"),
    dict(key="chloe_nguyen", stage="viewing_completed", follow_up_type="decision_pending", status="pending", scheduled_at=dt(2026, 2, 14, 12, 0), message_template="decision_pending_3days"),
    dict(key="christopher_adams", stage="lost", follow_up_type="no_response", status="pending", scheduled_at=dt(2026, 2, 14, 9, 0), message_template="no_response_3days"),
    # Due today
    dict(key="brian_jackson", stage="qualified", follow_up_type="no_response", status="pending", scheduled_at=dt(2026, 2, 17, 14, 0), message_template="no_response_24h"),
    dict(key="priya_nair", stage="qualified", follow_up_type="no_response", status="pending", scheduled_at=dt(2026, 2, 17, 15, 0), message_template="no_response_24h"),
    dict(key="marcus_reed", stage="qualified", follow_up_type="manual", status="pending", scheduled_at=dt(2026, 2, 17, 17, 0), message_template="no_response_24h"),
    dict(key="david_kim", stage="nurturing", follow_up_type="manual", status="pending", scheduled_at=dt(2026, 2, 17, 11, 0), message_template="no_response_3days"),
    # Upcoming this week
    dict(key="jennifer_thompson", stage="viewing_scheduled", follow_up_type="post_viewing", status="pending", scheduled_at=dt(2026, 2, 18, 18, 0), message_template="post_viewing_same_day"),
    dict(key="noah_bennett", stage="viewing_scheduled", follow_up_type="post_viewing", status="pending", scheduled_at=dt(2026, 2, 19, 18, 30), message_template="post_viewing_same_day"),
    dict(key="angela_foster", stage="offer_made", follow_up_type="objection_handling", status="pending", scheduled_at=dt(2026, 2, 19, 9, 30), message_template="price_objection"),
    dict(key="david_emily_rodriguez", stage="offer_made", follow_up_type="decision_pending", status="pending", scheduled_at=dt(2026, 2, 20, 10, 0), message_template="decision_pending_3days"),
    dict(key="emily_ross", stage="nurturing", follow_up_type="manual", status="pending", scheduled_at=dt(2026, 2, 21, 9, 0), message_template="no_response_3days"),
    # Already handled examples
    dict(key="michael_lisa_chen", stage="closed_won", follow_up_type="manual", status="sent", scheduled_at=dt(2026, 2, 14, 8, 0), sent_at=dt(2026, 2, 14, 8, 5), message_template="post_viewing_same_day"),
    dict(key="sarah_martinez", stage="under_contract", follow_up_type="manual", status="sent", scheduled_at=dt(2026, 2, 14, 12, 0), sent_at=dt(2026, 2, 14, 12, 7), message_template="decision_pending_3days"),
    dict(key="ethan_cole", stage="new_inquiry", follow_up_type="no_response", status="cancelled", scheduled_at=dt(2026, 2, 17, 12, 30), message_template="no_response_24h"),
]


def validate_seed_data() -> None:
    emails = [item["email"].strip().lower() for item in LEADS_DATA]
    dupes = [e for e, c in Counter(emails).items() if c > 1]
    if dupes:
        raise ValueError(f"Duplicate emails in seed data: {dupes}")

    for item in LEADS_DATA:
        if item["story_stage"] not in STORY_TO_DB_STAGE:
            raise ValueError(f"Unknown story_stage {item['story_stage']} for {item['key']}")


def ensure_schema_compat(db) -> None:
    required_lead_cols = {
        "budget_min": "INTEGER",
        "budget_max": "INTEGER",
        "bedrooms": "INTEGER",
        "bathrooms": "FLOAT",
        "preferred_neighborhoods": "TEXT",
        "timeline": "VARCHAR(64)",
        "temperature": "VARCHAR(16)",
        "qualification_score": "INTEGER",
        "qualification_status": "VARCHAR(64)",
        "missing_info": "JSON",
        "source_channel": "VARCHAR(32)",
        "source_identifier": "VARCHAR(255)",
        "is_real_estate_related": "BOOLEAN",
        "classification_notes": "TEXT",
        "current_stage": "VARCHAR(64)",
        "notes": "TEXT",
        "stage_changed_at": "TIMESTAMP",
        "last_contact_at": "TIMESTAMP",
        "next_follow_up_at": "TIMESTAMP",
        "created_at": "TIMESTAMP",
        "updated_at": "TIMESTAMP",
    }
    inspector = inspect(db.bind)
    lead_cols = {c["name"] for c in inspector.get_columns("leads")}
    missing = [(name, kind) for name, kind in required_lead_cols.items() if name not in lead_cols]
    if not missing:
        return

    with db.bind.begin() as conn:
        for name, kind in missing:
            conn.execute(text(f'ALTER TABLE "leads" ADD COLUMN "{name}" {kind}'))
            LOGGER.info("Added missing column leads.%s", name)


def reset_demo_rows(db) -> None:
    marker_like = f"{DEMO_TAG}:%"
    lead_ids = [
        row.id
        for row in db.query(models.Lead.id)
        .filter(models.Lead.source_identifier.like(marker_like))
        .all()
    ]
    if not lead_ids:
        return

    LOGGER.info("Resetting existing demo rows for %d leads", len(lead_ids))
    db.query(models.ConversationMessage).filter(models.ConversationMessage.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Conversation).filter(models.Conversation.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.FollowUp).filter(models.FollowUp.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Appointment).filter(models.Appointment.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.AIAction).filter(models.AIAction.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Lead).filter(models.Lead.id.in_(lead_ids)).delete(synchronize_session=False)
    db.commit()


def upsert_demo_profile(db) -> None:
    profile = db.query(models.AgentProfile).first()
    if profile is None:
        profile = models.AgentProfile()
        db.add(profile)

    profile.full_name = "Jessica Parker"
    profile.title = "Realtor | Austin, TX"
    profile.agency_name = "Lone Star Realty Group"
    profile.email = "jessica.parker@lonestarrealty.com"
    profile.phone = "(512) 555-1000"
    profile.license_number = "TX-RE-204812"
    profile.bio = (
        "Austin real estate specialist focused on relocations, first-time buyers, and family upgrades. "
        "Powered by RealtyFlow AI for rapid response and follow-up automation."
    )
    db.commit()


def seed_leads(db) -> Dict[str, models.Lead]:
    lead_columns = {col["name"] for col in inspect(db.bind).get_columns("leads")}

    def add_if_present(payload: Dict[str, object], key: str, value: object) -> None:
        if key in lead_columns:
            payload[key] = value

    lead_map: Dict[str, models.Lead] = {}
    for idx, item in enumerate(LEADS_DATA, start=1):
        qualification_status = (
            QUAL_FULLY_VALUE
            if item["qualification_score"] >= 85
            else QUAL_PARTIAL_VALUE
            if item["qualification_score"] >= 60
            else QUAL_UNQUAL_VALUE
        )
        payload: Dict[str, object] = {}
        add_if_present(payload, "name", item["name"])
        add_if_present(payload, "email", item["email"])
        add_if_present(payload, "phone", item["phone"])
        add_if_present(payload, "budget_min", item["budget_min"])
        add_if_present(payload, "budget_max", item["budget_max"])
        add_if_present(payload, "bedrooms", item["bedrooms"])
        add_if_present(payload, "bathrooms", item["bathrooms"])
        add_if_present(payload, "preferred_neighborhoods", item["preferred_neighborhoods"])
        add_if_present(payload, "timeline", item["timeline"])
        add_if_present(payload, "status", item["temperature"])
        add_if_present(payload, "temperature", item["temperature"])
        add_if_present(payload, "qualification_score", item["qualification_score"])
        add_if_present(payload, "qualification_status", qualification_status)
        add_if_present(payload, "current_stage", STORY_TO_DB_STAGE[item["story_stage"]])
        add_if_present(payload, "stage_changed_at", item["last_contact_at"])
        add_if_present(payload, "last_contact_at", item["last_contact_at"])
        add_if_present(payload, "next_follow_up_at", None)
        add_if_present(payload, "notes", f"[{DEMO_TAG}] story_stage={item['story_stage']} | {item['notes']}")
        add_if_present(payload, "source_channel", item["source_channel"])
        add_if_present(payload, "source_identifier", f"{DEMO_TAG}:{idx:02d}:{item['key']}")
        add_if_present(payload, "is_real_estate_related", True)
        add_if_present(payload, "classification_notes", f"demo_seed:{item['story_stage']}")
        add_if_present(payload, "created_at", item["created_at"])
        add_if_present(payload, "updated_at", item["last_contact_at"])

        lead = models.Lead(**payload)
        db.add(lead)
        db.flush()
        lead_map[item["key"]] = lead
        LOGGER.info("Lead created: %-28s | stage=%-16s | temp=%s", lead.name, item["story_stage"], item["temperature"])

    db.commit()
    return lead_map


def add_message(
    db,
    *,
    lead_id: int,
    type_: str,
    channel: str,
    direction: str,
    sender: str,
    subject: str,
    content: str,
    created_at: datetime,
    thread_id: str,
    reply_to_message_id: int | None = None,
    session_id: str | None = None,
) -> int:
    msg = models.ConversationMessage(
        lead_id=lead_id,
        type=type_,
        channel=channel,
        direction=direction,
        sender=sender,
        subject=subject,
        content=content,
        metadata_json=json.dumps(
            {
                "demo_tag": DEMO_TAG,
                "thread_id": thread_id,
                "reply_to_message_id": reply_to_message_id,
                "session_id": session_id,
            }
        ),
        created_at=created_at,
    )
    db.add(msg)
    db.flush()
    return msg.id


def seed_conversations(db, lead_map: Dict[str, models.Lead]) -> int:
    total = 0

    def create_exchange(
        key: str,
        *,
        when: datetime,
        inbound_subject: str,
        inbound_text: str,
        outbound_text: str,
        channel: str = "gmail",
    ) -> None:
        nonlocal total
        lead = lead_map[key]
        thread_id = f"{DEMO_TAG}:{key}:thread"
        in_type = "chat" if channel == "website" else "email_inbound"
        out_type = "chat" if channel == "website" else "email_outbound"
        in_id = add_message(
            db,
            lead_id=lead.id,
            type_=in_type,
            channel=channel,
            direction="inbound",
            sender="lead",
            subject=inbound_subject,
            content=inbound_text,
            created_at=when,
            thread_id=thread_id,
            session_id=(f"{DEMO_TAG}:{key}:session" if channel == "website" else None),
        )
        total += 1
        add_message(
            db,
            lead_id=lead.id,
            type_=out_type,
            channel=channel,
            direction="outbound",
            sender="ai",
            subject=f"Re: {inbound_subject}" if channel != "website" else None,
            content=outbound_text,
            created_at=when + timedelta(minutes=3),
            thread_id=thread_id,
            reply_to_message_id=in_id,
            session_id=(f"{DEMO_TAG}:{key}:session" if channel == "website" else None),
        )
        total += 1

    # baseline exchange for every lead (18 x 2 = 36 messages)
    for item in LEADS_DATA:
        key = item["key"]
        channel = "website" if item["source_channel"] == models.SourceChannelEnum.WEBSITE.value else "gmail"
        create_exchange(
            key,
            when=item["created_at"],
            inbound_subject="Property inquiry",
            inbound_text=(
                f"Hi Jessica, I'm interested in homes around {item['preferred_neighborhoods']} "
                f"with budget ${item['budget_min']:,}-${item['budget_max']:,}. Can you help?"
            ),
            outbound_text=(
                "Thanks for reaching out. I can help you shortlist matching properties and schedule viewings. "
                "I’ve noted your budget and preferences and will share options right away."
            ),
            channel=channel,
        )

    # richer threads for core story arcs
    create_exchange(
        "michael_lisa_chen",
        when=dt(2026, 2, 12, 18, 40),
        inbound_subject="Offer decision",
        inbound_text="We love the Westlake home at 123 Lake View Dr. Can we submit $875K all-cash?",
        outbound_text="Absolutely. I prepared the offer package and submitted it to the listing agent tonight.",
    )
    create_exchange(
        "sarah_martinez",
        when=dt(2026, 2, 12, 16, 20),
        inbound_subject="VA loan docs",
        inbound_text="Can you explain next steps after inspection with my VA lender?",
        outbound_text="Yes. I sent a checklist with appraisal, lender review, and closing milestones for your timeline.",
    )
    create_exchange(
        "robert_amanda_williams",
        when=dt(2026, 2, 16, 9, 0),
        inbound_subject="Need newer homes",
        inbound_text="We didn't love the older finishes. Any modern 4-bed options near Lake Travis?",
        outbound_text="I pulled 3 newly listed modern homes and set a follow-up call to review them today.",
    )
    create_exchange(
        "jennifer_thompson",
        when=dt(2026, 2, 16, 20, 15),
        inbound_subject="Neighborhood comparison",
        inbound_text="Which area feels more walkable: Hyde Park or North Loop?",
        outbound_text="Both are great; Hyde Park is quieter, North Loop is trendier. I planned tomorrow’s route for both.",
        channel="website",
    )

    db.commit()
    LOGGER.info("Conversation messages created: %d", total)
    return total


def seed_appointments(db, lead_map: Dict[str, models.Lead]) -> int:
    # Reflect the live DB table so this seeder works even if appointment columns
    # differ slightly across environments.
    appointments_table = Table("appointments", MetaData(), autoload_with=db.bind)
    columns = {c.name for c in appointments_table.columns}

    time_col = next(
        (c for c in ("scheduled_time", "scheduled_datetime", "start_time", "appointment_time") if c in columns),
        None,
    )
    address_col = next(
        (c for c in ("property_address", "address", "location", "title") if c in columns),
        None,
    )
    booking_col = next((c for c in ("cal_booking_id", "calendar_event_id", "booking_id") if c in columns), None)
    status_col = "status" if "status" in columns else None
    lead_col = "lead_id" if "lead_id" in columns else None
    created_col = "created_at" if "created_at" in columns else None

    if not lead_col:
        LOGGER.warning("Appointments table has no lead_id column; skipping appointment seed.")
        return 0
    if not time_col:
        LOGGER.warning("Appointments table has no time column; skipping appointment seed.")
        return 0
    if not address_col:
        LOGGER.warning("Appointments table has no address/title column; skipping appointment seed.")
        return 0

    count = 0
    for idx, appt in enumerate(APPOINTMENTS_DATA, start=1):
        payload = {
            lead_col: lead_map[appt["key"]].id,
            address_col: appt["property_address"],
            time_col: appt["when"],
        }
        if booking_col:
            payload[booking_col] = f"{DEMO_TAG}-cal-{idx:03d}"
        if status_col:
            payload[status_col] = appt["status"]
        if created_col:
            payload[created_col] = appt["when"] - timedelta(hours=20)
        if "reminder_24h_sent" in columns:
            payload["reminder_24h_sent"] = False
        if "reminder_1h_sent" in columns:
            payload["reminder_1h_sent"] = False

        db.execute(appointments_table.insert().values(**payload))
        count += 1
    db.commit()
    LOGGER.info("Appointments created: %d", count)
    return count


def seed_followups(db, lead_map: Dict[str, models.Lead]) -> int:
    count = 0
    for item in FOLLOW_UPS_DATA:
        stage = STORY_TO_DB_STAGE.get(item["stage"], models.FollowUpStage.CONTACTED.value)
        follow_type = item["follow_up_type"]
        # map custom labels into enum-supported values
        if follow_type not in {
            models.FollowUpType.NO_RESPONSE.value,
            models.FollowUpType.POST_VIEWING.value,
            models.FollowUpType.OBJECTION_HANDLING.value,
            models.FollowUpType.DECISION_PENDING.value,
            models.FollowUpType.MANUAL.value,
        }:
            follow_type = models.FollowUpType.MANUAL.value

        row = models.FollowUp(
            lead_id=lead_map[item["key"]].id,
            stage=stage,
            follow_up_type=follow_type,
            scheduled_at=item["scheduled_at"],
            sent_at=item.get("sent_at"),
            status=item["status"],
            message_template=item["message_template"],
            metadata_json=json.dumps({"demo_tag": DEMO_TAG, "story_stage": item["stage"]}),
            created_at=item["scheduled_at"] - timedelta(hours=6),
            updated_at=item["scheduled_at"] - timedelta(hours=3),
        )
        db.add(row)
        count += 1
    db.commit()
    LOGGER.info("Follow-ups created: %d", count)
    return count


def seed_ai_actions(db, lead_map: Dict[str, models.Lead]) -> int:
    events: List[Tuple[str, str, str, str, datetime, datetime | None]] = [
        # Monday inquiries + AI response speed
        ("michael_lisa_chen", "email_sent", "AI responded to inquiry in 45 seconds", "completed", dt(2026, 2, 10, 9, 31), dt(2026, 2, 10, 9, 31)),
        ("michael_lisa_chen", "lead_scored", "Qualified as HOT lead (score: 98)", "completed", dt(2026, 2, 10, 9, 31), dt(2026, 2, 10, 9, 31)),
        ("michael_lisa_chen", "appointment_booked", "Viewing route booked for 3 homes", "completed", dt(2026, 2, 10, 20, 30), dt(2026, 2, 10, 20, 30)),
        ("sophia_anderson", "email_sent", "AI sent qualification response", "completed", dt(2026, 2, 17, 13, 46), dt(2026, 2, 17, 13, 47)),
        ("olivia_brooks", "email_sent", "Weekend inquiry auto-response sent", "completed", dt(2026, 2, 16, 11, 21), dt(2026, 2, 16, 11, 21)),
        ("ethan_cole", "email_sent", "Weekend inquiry response sent", "completed", dt(2026, 2, 16, 18, 6), dt(2026, 2, 16, 18, 7)),
        # Tuesday viewings
        ("robert_amanda_williams", "appointment_booked", "Tuesday viewing block confirmed", "completed", dt(2026, 2, 11, 18, 10), dt(2026, 2, 11, 18, 11)),
        ("sarah_martinez", "appointment_booked", "Townhome tour scheduled", "completed", dt(2026, 2, 3, 9, 5), dt(2026, 2, 3, 9, 6)),
        # Wednesday follow-ups + offer
        ("david_emily_rodriguez", "follow_up_scheduled", "Post-viewing follow-up scheduled", "completed", dt(2026, 2, 12, 19, 0), dt(2026, 2, 12, 19, 0)),
        ("david_emily_rodriguez", "offer_submitted", "Offer submitted at $625K", "completed", dt(2026, 2, 13, 10, 10), dt(2026, 2, 13, 10, 10)),
        # Thursday hot lead
        ("jennifer_thompson", "lead_scored", "Hot relocation lead, urgent timeline", "completed", dt(2026, 2, 15, 19, 32), dt(2026, 2, 15, 19, 33)),
        ("jennifer_thompson", "appointment_booked", "3 tours scheduled for Feb 18", "completed", dt(2026, 2, 17, 8, 55), dt(2026, 2, 17, 8, 56)),
        # Friday closing
        ("michael_lisa_chen", "contract_milestone", "Offer accepted and closing package initiated", "completed", dt(2026, 2, 14, 17, 45), dt(2026, 2, 14, 17, 46)),
        ("michael_lisa_chen", "closed_won", "Deal marked closed won at $875K", "completed", dt(2026, 2, 20, 14, 0), dt(2026, 2, 20, 14, 0)),
        # Nurture / automation stream
        ("david_kim", "follow_up_scheduled", "Monthly nurture email queued", "completed", dt(2026, 2, 8, 9, 0), dt(2026, 2, 8, 9, 0)),
        ("david_kim", "price_alert", "Price trend update sent for Domain area", "completed", dt(2026, 2, 15, 8, 5), dt(2026, 2, 15, 8, 6)),
        ("emily_ross", "follow_up_scheduled", "Long-term nurture check-in scheduled", "completed", dt(2026, 2, 16, 9, 46), dt(2026, 2, 16, 9, 47)),
        ("christopher_adams", "follow_up_scheduled", "No-response sequence initiated", "completed", dt(2026, 2, 8, 9, 0), dt(2026, 2, 8, 9, 0)),
        ("christopher_adams", "lead_marked_lost", "Marked closed_lost after no engagement", "completed", dt(2026, 2, 15, 9, 0), dt(2026, 2, 15, 9, 0)),
        # additional pipeline activities
        ("angela_foster", "property_recommendation", "Sent 2 new listings matching negotiation fallback", "completed", dt(2026, 2, 17, 10, 15), dt(2026, 2, 17, 10, 16)),
        ("kevin_patel", "contract_milestone", "Inspection contingency passed", "completed", dt(2026, 2, 16, 12, 0), dt(2026, 2, 16, 12, 1)),
        ("brian_jackson", "lead_scored", "Qualified as warm lead (score 72)", "completed", dt(2026, 2, 14, 10, 17), dt(2026, 2, 14, 10, 17)),
        ("priya_nair", "lead_scored", "Qualified as warm lead (score 75)", "completed", dt(2026, 2, 13, 15, 42), dt(2026, 2, 13, 15, 42)),
        ("marcus_reed", "follow_up_scheduled", "Due-today follow-up queued", "scheduled", dt(2026, 2, 17, 11, 0), None),
        ("noah_bennett", "appointment_reminder", "24h reminder queued for viewing", "scheduled", dt(2026, 2, 18, 11, 0), None),
        ("robert_amanda_williams", "property_recommendation", "Sent modern listings after feedback", "completed", dt(2026, 2, 16, 9, 5), dt(2026, 2, 16, 9, 6)),
        ("sarah_martinez", "follow_up_email", "Post-offer milestone follow-up sent", "completed", dt(2026, 2, 14, 12, 7), dt(2026, 2, 14, 12, 7)),
    ]

    count = 0
    for key, action_type, desc, status, sched, done in events:
        row = models.AIAction(
            lead_id=lead_map[key].id,
            action_type=action_type,
            description=f"[{DEMO_TAG}] {desc}",
            status=status,
            scheduled_time=sched,
            completed_time=done,
            created_at=sched,
        )
        db.add(row)
        count += 1
    db.commit()
    LOGGER.info("AI actions created: %d", count)
    return count


def print_summary(db, lead_map: Dict[str, models.Lead], created_counts: Dict[str, int]) -> None:
    leads = list(lead_map.values())
    stage_counter = Counter()
    story_stage_counter = Counter()
    temp_counter = Counter([l.temperature for l in leads])

    for l in leads:
        stage_counter[l.current_stage] += 1
        story_stage = "unknown"
        if l.notes and "story_stage=" in l.notes:
            story_stage = l.notes.split("story_stage=", 1)[1].split("|", 1)[0].strip()
        story_stage_counter[story_stage] += 1

    pending_followups = (
        db.query(func.count(models.FollowUp.id))
        .join(models.Lead, models.Lead.id == models.FollowUp.lead_id)
        .filter(models.Lead.source_identifier.like(f"{DEMO_TAG}:%"))
        .filter(models.FollowUp.status == models.FollowUpStatus.PENDING.value)
        .scalar()
        or 0
    )
    active_appointments = (
        db.query(func.count(models.Appointment.id))
        .join(models.Lead, models.Lead.id == models.Appointment.lead_id)
        .filter(models.Lead.source_identifier.like(f"{DEMO_TAG}:%"))
        .filter(models.Appointment.status == "scheduled")
        .scalar()
        or 0
    )
    won = story_stage_counter.get("closed_won", 0)
    lost = story_stage_counter.get("lost", 0)
    total = len(leads)
    conversion = (won / max(1, won + lost)) * 100

    print("\n" + "=" * 78)
    print("REALTYFLOW AI - DAY IN THE LIFE USA DEMO SEEDED")
    print("=" * 78)
    print(f"Tag: {DEMO_TAG}")
    print(f"Story window: Feb 10-17, 2026 (Austin, TX)")
    print("\nEntities created:")
    print(f"- Leads: {created_counts['leads']}")
    print(f"- Conversation messages: {created_counts['messages']}")
    print(f"- Appointments: {created_counts['appointments']}")
    print(f"- Follow-ups: {created_counts['followups']}")
    print(f"- AI actions: {created_counts['actions']}")

    print("\nPipeline distribution (story stage):")
    for k in [
        "new_inquiry",
        "qualified",
        "viewing_scheduled",
        "viewing_completed",
        "offer_made",
        "under_contract",
        "closed_won",
        "nurturing",
        "lost",
    ]:
        print(f"- {k}: {story_stage_counter.get(k, 0)}")

    print("\nTemperature distribution:")
    print(f"- hot: {temp_counter.get(models.LeadStatus.HOT.value, 0)}")
    print(f"- warm: {temp_counter.get(models.LeadStatus.WARM.value, 0)}")
    print(f"- cold: {temp_counter.get(models.LeadStatus.COLD.value, 0)}")

    print("\nConversion metrics:")
    print(f"- Won: {won}")
    print(f"- Lost: {lost}")
    print(f"- Win rate (won vs won+lost): {conversion:.1f}%")

    print("\nOps snapshot:")
    print(f"- Active appointments: {active_appointments}")
    print(f"- Pending follow-ups: {pending_followups}")

    print("\nWeek timeline highlights:")
    print("- Monday (Feb 10): 3 new inquiries handled, AI responded within minutes.")
    print("- Tuesday (Feb 11): 2 viewing appointments completed.")
    print("- Wednesday (Feb 12-13): post-viewing follow-ups, 1 offer submitted.")
    print("- Thursday (Feb 15): urgent relocation lead qualified and routed.")
    print("- Friday (Feb 14/20 milestone): quick-close success story recorded.")
    print("- Weekend (Feb 15-16): 2 website inquiries auto-handled.")

    print("\nSuccess stories:")
    print("- Michael & Lisa Chen: inquiry -> tours -> offer accepted -> closed won.")
    print("- Sarah Martinez: first-time buyer journey -> under contract.")
    print("=" * 78 + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed day-in-life USA demo data")
    parser.add_argument(
        "--no-reset",
        action="store_true",
        help="Do not delete existing demo rows before seeding",
    )
    args = parser.parse_args()

    validate_seed_data()
    db = SessionLocal()
    db.expire_on_commit = False
    try:
        ensure_schema_compat(db)
        if not args.no_reset:
            reset_demo_rows(db)

        upsert_demo_profile(db)
        lead_map = seed_leads(db)
        msg_count = seed_conversations(db, lead_map)
        appt_count = seed_appointments(db, lead_map)
        fu_count = seed_followups(db, lead_map)
        action_count = seed_ai_actions(db, lead_map)

        created = {
            "leads": len(lead_map),
            "messages": msg_count,
            "appointments": appt_count,
            "followups": fu_count,
            "actions": action_count,
        }
        print_summary(db, lead_map, created)
    finally:
        db.close()


if __name__ == "__main__":
    main()
