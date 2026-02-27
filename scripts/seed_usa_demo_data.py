from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import sys

from sqlalchemy import MetaData, Table

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.database.connection import SessionLocal, init_db
from backend.database import models

DEMO_TAG = "demo_usa_week_in_life_2026w09"
NOW = datetime.now(UTC).replace(tzinfo=None, second=0, microsecond=0)


def us_phone(area: str, suffix: str) -> str:
    return f"({area}) 555-{suffix}"


def iso_ts(days_ago: int, hour: int, minute: int = 0) -> datetime:
    base = NOW - timedelta(days=days_ago)
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


LEADS_DATA = [
    {
        "name": "Sarah Martinez",
        "email": "sarah.martinez.aus@gmail.com",
        "phone": us_phone("512", "2847"),
        "budget_min": 350000,
        "budget_max": 475000,
        "bedrooms": 2,
        "bathrooms": 2,
        "preferred_neighborhoods": "Hyde Park, South Lamar",
        "timeline": "1 month",
        "temperature": "hot",
        "score": 92,
        "stage": "under_contract",
        "source_channel": "gmail",
        "notes": "First-time buyer with VA loan pre-approval. Offer accepted at $388K; inspection complete.",
        "created_at": iso_ts(17, 9, 20),
    },
    {
        "name": "Michael Chen",
        "email": "mchen.relo@gmail.com",
        "phone": us_phone("206", "7834"),
        "budget_min": 900000,
        "budget_max": 1200000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Palo Alto, Los Altos",
        "timeline": "immediate",
        "temperature": "hot",
        "score": 95,
        "stage": "viewing_scheduled",
        "source_channel": "gmail",
        "notes": "Tech executive relocating from Seattle. Cash buyer. Tour booked for tomorrow.",
        "created_at": iso_ts(2, 11, 10),
    },
    {
        "name": "Robert and Emily Williams",
        "email": "williams.family@outlook.com",
        "phone": us_phone("305", "8923"),
        "budget_min": 650000,
        "budget_max": 850000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Coral Gables, Coconut Grove",
        "timeline": "immediate",
        "temperature": "hot",
        "score": 98,
        "stage": "closed_won",
        "source_channel": "gmail",
        "notes": "Closed on a 4-bed in Coral Gables at $735K. Referral source for future clients.",
        "created_at": iso_ts(16, 10, 0),
    },
    {
        "name": "Daniel Thompson",
        "email": "dan.thompson.tx@yahoo.com",
        "phone": us_phone("512", "6691"),
        "budget_min": 500000,
        "budget_max": 680000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Westlake, Hyde Park",
        "timeline": "1 month",
        "temperature": "hot",
        "score": 89,
        "stage": "offer_made",
        "source_channel": "gmail",
        "notes": "Move-up buyer. Financing approved. Counteroffer expected today.",
        "created_at": iso_ts(11, 15, 40),
    },
    {
        "name": "Priya Patel",
        "email": "priya.patel.home@gmail.com",
        "phone": us_phone("480", "4482"),
        "budget_min": 700000,
        "budget_max": 900000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Scottsdale, Chandler",
        "timeline": "1 month",
        "temperature": "hot",
        "score": 88,
        "stage": "viewing_completed",
        "source_channel": "gmail",
        "notes": "Physician couple. Finished weekend tours and narrowing to two homes.",
        "created_at": iso_ts(9, 9, 5),
    },
    {
        "name": "Marcus Johnson",
        "email": "marcus.johnson.dfw@gmail.com",
        "phone": us_phone("214", "7740"),
        "budget_min": 600000,
        "budget_max": 780000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Plano, Frisco",
        "timeline": "1 month",
        "temperature": "hot",
        "score": 90,
        "stage": "under_contract",
        "source_channel": "gmail",
        "notes": "Corporate relocation package approved. Earnest money deposited.",
        "created_at": iso_ts(8, 14, 25),
    },
    {
        "name": "Jennifer Thompson",
        "email": "jthompson2026@yahoo.com",
        "phone": us_phone("720", "4521"),
        "budget_min": 575000,
        "budget_max": 760000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Cherry Creek, Washington Park",
        "timeline": "3 months",
        "temperature": "warm",
        "score": 74,
        "stage": "qualified",
        "source_channel": "gmail",
        "notes": "Growing family. Must sell current condo before final purchase.",
        "created_at": iso_ts(14, 13, 10),
    },
    {
        "name": "Christopher Adams",
        "email": "cadams.austin@outlook.com",
        "phone": us_phone("512", "9934"),
        "budget_min": 420000,
        "budget_max": 560000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "South Lamar, Hyde Park",
        "timeline": "2 months",
        "temperature": "warm",
        "score": 65,
        "stage": "lost",
        "source_channel": "gmail",
        "notes": "Stopped responding after 3 follow-ups; likely paused search due to job uncertainty.",
        "created_at": iso_ts(12, 10, 45),
    },
    {
        "name": "Angela Brooks",
        "email": "angela.brooks.miami@gmail.com",
        "phone": us_phone("305", "7812"),
        "budget_min": 520000,
        "budget_max": 680000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Coconut Grove, Coral Gables",
        "timeline": "6 months",
        "temperature": "warm",
        "score": 61,
        "stage": "new_inquiry",
        "source_channel": "gmail",
        "notes": "First inquiry this morning. Wants walkable schools and shorter commute.",
        "created_at": iso_ts(1, 8, 55),
    },
    {
        "name": "Kevin Nguyen",
        "email": "kevin.nguyen.phx@gmail.com",
        "phone": us_phone("602", "7619"),
        "budget_min": 450000,
        "budget_max": 620000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Tempe, Chandler",
        "timeline": "3 months",
        "temperature": "warm",
        "score": 70,
        "stage": "qualified",
        "source_channel": "gmail",
        "notes": "Engineer and spouse expecting first child. Comparing school districts.",
        "created_at": iso_ts(7, 16, 35),
    },
    {
        "name": "Olivia Carter",
        "email": "olivia.carter.bay@gmail.com",
        "phone": us_phone("650", "3984"),
        "budget_min": 1200000,
        "budget_max": 1800000,
        "bedrooms": 3,
        "bathrooms": 3,
        "preferred_neighborhoods": "Palo Alto, Los Altos",
        "timeline": "1 month",
        "temperature": "warm",
        "score": 79,
        "stage": "viewing_scheduled",
        "source_channel": "gmail",
        "notes": "Dual-income buyers relocating from NYC. Need home office and quick close.",
        "created_at": iso_ts(4, 12, 30),
    },
    {
        "name": "Ethan Rivera",
        "email": "ethan.rivera.dfw@yahoo.com",
        "phone": us_phone("972", "6452"),
        "budget_min": 480000,
        "budget_max": 640000,
        "bedrooms": 4,
        "bathrooms": 3,
        "preferred_neighborhoods": "Frisco, Plano",
        "timeline": "6 weeks",
        "temperature": "warm",
        "score": 76,
        "stage": "offer_made",
        "source_channel": "gmail",
        "notes": "Submitted offer with appraisal contingency. Waiting on seller response.",
        "created_at": iso_ts(6, 11, 5),
    },
    {
        "name": "Rachel Lee",
        "email": "rachel.lee.denver@gmail.com",
        "phone": us_phone("303", "6077"),
        "budget_min": 680000,
        "budget_max": 860000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Washington Park, Cherry Creek",
        "timeline": "2 months",
        "temperature": "warm",
        "score": 73,
        "stage": "viewing_completed",
        "source_channel": "gmail",
        "notes": "Viewed 4 homes last weekend. Concerned about HOA restrictions.",
        "created_at": iso_ts(5, 15, 15),
    },
    {
        "name": "Nina Shah",
        "email": "nina.shah.boston@outlook.com",
        "phone": us_phone("617", "7348"),
        "budget_min": 700000,
        "budget_max": 980000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Cambridge, Somerville",
        "timeline": "6 months",
        "temperature": "warm",
        "score": 62,
        "stage": "nurturing",
        "source_channel": "gmail",
        "notes": "Current lease ends this summer. Wants monthly neighborhood trend updates.",
        "created_at": iso_ts(10, 9, 50),
    },
    {
        "name": "David Kim",
        "email": "dkim.atlanta@gmail.com",
        "phone": us_phone("404", "3367"),
        "budget_min": 330000,
        "budget_max": 460000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Decatur, Virginia Highland",
        "timeline": "8 months",
        "temperature": "cold",
        "score": 44,
        "stage": "nurturing",
        "source_channel": "gmail",
        "notes": "Early-stage buyer still building down payment. Engages with market digest emails.",
        "created_at": iso_ts(18, 8, 40),
    },
    {
        "name": "Carlos Mendoza",
        "email": "carlos.mendoza.az@yahoo.com",
        "phone": us_phone("480", "8215"),
        "budget_min": 300000,
        "budget_max": 420000,
        "bedrooms": 2,
        "bathrooms": 2,
        "preferred_neighborhoods": "Tempe, Scottsdale",
        "timeline": "9 months",
        "temperature": "cold",
        "score": 38,
        "stage": "nurturing",
        "source_channel": "gmail",
        "notes": "Considering condo purchase after job probation period ends.",
        "created_at": iso_ts(15, 14, 20),
    },
    {
        "name": "Emma Wilson",
        "email": "emma.wilson.atl@gmail.com",
        "phone": us_phone("470", "5916"),
        "budget_min": 280000,
        "budget_max": 390000,
        "bedrooms": 2,
        "bathrooms": 2,
        "preferred_neighborhoods": "Decatur, Virginia Highland",
        "timeline": "12 months",
        "temperature": "cold",
        "score": 35,
        "stage": "new_inquiry",
        "source_channel": "gmail",
        "notes": "Just started browsing; requested beginner buyer guide and lender referrals.",
        "created_at": iso_ts(0, 9, 10),
    },
    {
        "name": "Brian O'Connor",
        "email": "brian.oconnor.dallas@outlook.com",
        "phone": us_phone("214", "7759"),
        "budget_min": 350000,
        "budget_max": 520000,
        "bedrooms": 3,
        "bathrooms": 2,
        "preferred_neighborhoods": "Plano, Frisco",
        "timeline": "6 months",
        "temperature": "cold",
        "score": 55,
        "stage": "qualified",
        "source_channel": "gmail",
        "notes": "Pre-approved but waiting for bonus payout before active touring.",
        "created_at": iso_ts(13, 12, 5),
    },
]

CONVERSATIONS_DATA = [
    {
        "lead_email": "sarah.martinez.aus@gmail.com",
        "subject": "VA loan buyer looking in Hyde Park",
        "lead_message": "Hi, I'm pre-approved for a VA loan and want a 2-bedroom in Hyde Park or South Lamar. Can we tour this week?",
        "ai_response": "Absolutely. I shortlisted four homes in your range and can schedule tours Thursday afternoon or Saturday morning.",
        "days_ago": 17,
        "follow_up": (
            "Thursday works for me. Can we start near South Lamar?",
            "Perfect. I sent a route and confirmations for 2:00 PM Thursday.",
        ),
    },
    {
        "lead_email": "mchen.relo@gmail.com",
        "subject": "Need a 4BR quickly in Palo Alto",
        "lead_message": "Relocating from Seattle in two weeks. All-cash, looking in Palo Alto or Los Altos.",
        "ai_response": "Great fit. I booked a three-home tour tomorrow at 1 PM and sent listing packets.",
        "days_ago": 2,
    },
    {
        "lead_email": "jthompson2026@yahoo.com",
        "subject": "Family home in Denver",
        "lead_message": "We need 4 bedrooms in Cherry Creek or Wash Park, but we still need to list our condo first.",
        "ai_response": "Understood. I outlined a bridge plan so you can prep your listing while we track matching homes.",
        "days_ago": 14,
        "follow_up": (
            "Can we review school zones this week?",
            "Yes, I prepared a side-by-side school and commute comparison for Friday.",
        ),
    },
    {
        "lead_email": "olivia.carter.bay@gmail.com",
        "subject": "Relocating from NYC, need home office",
        "lead_message": "We need 3 bedrooms and dedicated office space in Palo Alto or Los Altos within a month.",
        "ai_response": "I identified two move-in-ready homes and one off-market option that match your timeline.",
        "days_ago": 4,
    },
    {
        "lead_email": "priya.patel.home@gmail.com",
        "subject": "After weekend tours",
        "lead_message": "We liked two Scottsdale homes but are worried about HOA rules for short-term rentals.",
        "ai_response": "I pulled HOA docs and highlighted restrictions so you can compare both options clearly.",
        "days_ago": 9,
    },
    {
        "lead_email": "ethan.rivera.dfw@yahoo.com",
        "subject": "Offer submitted in Frisco",
        "lead_message": "Can we improve our offer terms without increasing the price too much?",
        "ai_response": "Yes. I drafted an escalation and tighter option period to strengthen your offer position.",
        "days_ago": 6,
    },
    {
        "lead_email": "angela.brooks.miami@gmail.com",
        "subject": "First inquiry in Miami",
        "lead_message": "Hi, looking in Coconut Grove or Coral Gables with good schools and easy downtown access.",
        "ai_response": "Great areas. I sent a starter shortlist and a financing checklist for your six-month timeline.",
        "days_ago": 1,
    },
    {
        "lead_email": "rachel.lee.denver@gmail.com",
        "subject": "Post-tour feedback",
        "lead_message": "Loved the location on Washington Park but not the floor plan. Any alternatives?",
        "ai_response": "I found two similar homes nearby with better layouts and shared a comparison sheet.",
        "days_ago": 5,
    },
    {
        "lead_email": "williams.family@outlook.com",
        "subject": "Closing timeline",
        "lead_message": "Can we still close before the kids' school break?",
        "ai_response": "Yes. Your lender and title timeline supports closing next week; I sent milestone dates.",
        "days_ago": 16,
    },
]

APPOINTMENTS_DATA = [
    {
        "lead_email": "williams.family@outlook.com",
        "title": "Property tour and final walkthrough",
        "start": iso_ts(6, 10, 0),
        "end": iso_ts(6, 12, 0),
        "status": "completed",
        "location": "Coral Gables, FL",
        "notes": "Viewed 2 homes and confirmed final choice.",
    },
    {
        "lead_email": "priya.patel.home@gmail.com",
        "title": "Scottsdale weekend tours",
        "start": iso_ts(3, 14, 0),
        "end": iso_ts(3, 16, 30),
        "status": "completed",
        "location": "Scottsdale, AZ",
        "notes": "Two strong options; awaiting HOA clarification.",
    },
    {
        "lead_email": "rachel.lee.denver@gmail.com",
        "title": "Denver follow-up showings",
        "start": iso_ts(1, 11, 0),
        "end": iso_ts(1, 13, 0),
        "status": "completed",
        "location": "Washington Park, Denver",
        "notes": "One property shortlisted for second viewing.",
    },
    {
        "lead_email": "jthompson2026@yahoo.com",
        "title": "Pipeline call: prep listing and buyer timing",
        "start": iso_ts(0, 14, 0),
        "end": iso_ts(0, 14, 30),
        "status": "scheduled",
        "location": "Phone Call",
        "notes": "Review timeline, lender updates, and school priorities.",
    },
    {
        "lead_email": "mchen.relo@gmail.com",
        "title": "Palo Alto and Los Altos tour",
        "start": iso_ts(-1, 13, 0),
        "end": iso_ts(-1, 16, 0),
        "status": "scheduled",
        "location": "Palo Alto, CA",
        "notes": "Cash buyer tour for 3 listings.",
    },
    {
        "lead_email": "olivia.carter.bay@gmail.com",
        "title": "Second-look property tour",
        "start": iso_ts(-2, 10, 30),
        "end": iso_ts(-2, 12, 0),
        "status": "cancelled",
        "location": "Los Altos, CA",
        "notes": "Cancelled due to travel; reschedule requested.",
    },
]

FOLLOW_UPS_DATA = [
    {
        "lead_email": "rachel.lee.denver@gmail.com",
        "follow_up_type": "post_viewing",
        "scheduled_at": iso_ts(3, 10, 0),
        "status": "pending",
        "stage": "viewing_completed",
    },
    {
        "lead_email": "ethan.rivera.dfw@yahoo.com",
        "follow_up_type": "price_drop",
        "scheduled_at": iso_ts(2, 13, 0),
        "status": "pending",
        "stage": "offer_made",
    },
    {
        "lead_email": "brian.oconnor.dallas@outlook.com",
        "follow_up_type": "no_response",
        "scheduled_at": iso_ts(2, 16, 0),
        "status": "pending",
        "stage": "qualified",
    },
    {
        "lead_email": "jthompson2026@yahoo.com",
        "follow_up_type": "no_response",
        "scheduled_at": iso_ts(0, 10, 0),
        "status": "pending",
        "stage": "qualified",
    },
    {
        "lead_email": "sarah.martinez.aus@gmail.com",
        "follow_up_type": "post_viewing",
        "scheduled_at": iso_ts(0, 12, 30),
        "status": "pending",
        "stage": "under_contract",
    },
    {
        "lead_email": "angela.brooks.miami@gmail.com",
        "follow_up_type": "nurture",
        "scheduled_at": iso_ts(0, 15, 0),
        "status": "pending",
        "stage": "new_inquiry",
    },
    {
        "lead_email": "emma.wilson.atl@gmail.com",
        "follow_up_type": "price_drop",
        "scheduled_at": iso_ts(0, 17, 0),
        "status": "pending",
        "stage": "new_inquiry",
    },
    {
        "lead_email": "d kim.atlanta@gmail.com",
        "follow_up_type": "nurture",
        "scheduled_at": iso_ts(-2, 11, 0),
        "status": "pending",
        "stage": "nurturing",
    },
    {
        "lead_email": "nina.shah.boston@outlook.com",
        "follow_up_type": "nurture",
        "scheduled_at": iso_ts(-4, 14, 0),
        "status": "pending",
        "stage": "nurturing",
    },
    {
        "lead_email": "kevin.nguyen.phx@gmail.com",
        "follow_up_type": "no_response",
        "scheduled_at": iso_ts(-6, 9, 30),
        "status": "pending",
        "stage": "qualified",
    },
]

# fix typo in follow-up email mapping while keeping data definition compact above
for followup in FOLLOW_UPS_DATA:
    if followup["lead_email"] == "d kim.atlanta@gmail.com":
        followup["lead_email"] = "dkim.atlanta@gmail.com"


def qualification_status_for(score: int) -> str:
    if score >= 85:
        return "fully_qualified"
    if score >= 60:
        return "partially_qualified"
    return "unqualified"


def cleanup_existing_demo_data(db) -> None:
    source_identifier_col = getattr(models.Lead, "source_identifier", None)
    notes_col = getattr(models.Lead, "notes", None)

    query = db.query(models.Lead.id)
    if source_identifier_col is not None:
        query = query.filter(source_identifier_col.like(f"{DEMO_TAG}:%"))
    elif notes_col is not None:
        query = query.filter(notes_col.like(f"%[{DEMO_TAG}]%"))
    else:
        return

    lead_ids = [row.id for row in query.all()]
    if not lead_ids:
        return

    db.query(models.ConversationMessage).filter(models.ConversationMessage.lead_id.in_(lead_ids)).delete(
        synchronize_session=False
    )
    db.query(models.FollowUp).filter(models.FollowUp.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Appointment).filter(models.Appointment.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.AIAction).filter(models.AIAction.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Conversation).filter(models.Conversation.lead_id.in_(lead_ids)).delete(synchronize_session=False)
    db.query(models.Lead).filter(models.Lead.id.in_(lead_ids)).delete(synchronize_session=False)
    db.commit()


def seed_leads(db):
    lead_cols = {c.name for c in models.Lead.__table__.columns}
    lead_map = {}

    print(f"Creating {len(LEADS_DATA)} leads...")
    for idx, item in enumerate(LEADS_DATA, start=1):
        status = item["temperature"] if item["stage"] not in {"closed_won", "lost"} else item["stage"]
        payload = {
            "name": item["name"],
            "email": item["email"],
            "phone": item["phone"],
            "budget_min": item["budget_min"],
            "budget_max": item["budget_max"],
            "bedrooms": item["bedrooms"],
            "bathrooms": item["bathrooms"],
            "preferred_neighborhoods": item["preferred_neighborhoods"],
            "timeline": item["timeline"],
            "status": status,
            "temperature": item["temperature"],
            "lead_score": item["score"],
            "qualification_status": qualification_status_for(item["score"]),
            "current_stage": item["stage"],
            "notes": f"[{DEMO_TAG}] {item['notes']}",
            "source_channel": item["source_channel"],
            "source_identifier": f"{DEMO_TAG}:{idx:02d}:{item['email']}",
            "created_at": item["created_at"],
            "updated_at": item["created_at"] + timedelta(minutes=2),
        }

        optional = {
            "must_have_features": "Good school zone, low commute, updated kitchen",
            "source": "website",
            "pre_approved": item["score"] >= 70,
            "stage_changed_at": item["created_at"] + timedelta(minutes=5),
            "last_contact_at": min(item["created_at"] + timedelta(days=1), NOW),
            "next_follow_up_at": NOW + timedelta(days=3),
            "is_real_estate_related": True,
            "classification_notes": f"demo_seed:{item['stage']}",
        }
        payload.update({k: v for k, v in optional.items() if k in lead_cols})
        payload = {k: v for k, v in payload.items() if k in lead_cols}

        lead = models.Lead(**payload)
        db.add(lead)
        db.flush()
        lead_map[item["email"]] = lead

        temp_icon = "🔥" if item["temperature"] == "hot" else "🟡" if item["temperature"] == "warm" else "❄️"
        print(f"  ✅ {temp_icon} {lead.name} ({item['stage']}, score: {item['score']})")

    db.commit()
    return lead_map


def seed_conversations(db, lead_map):
    print("\nCreating conversations...")
    total_messages = 0
    for conv in CONVERSATIONS_DATA:
        lead = lead_map.get(conv["lead_email"])
        if not lead:
            continue

        base_time = NOW - timedelta(days=conv["days_ago"])
        base_time = base_time.replace(hour=9, minute=15)
        thread_id = f"{DEMO_TAG}:{lead.id}:thread"

        inbound = models.ConversationMessage(
            lead_id=lead.id,
            type="email_inbound",
            channel="gmail",
            direction="inbound",
            sender="lead",
            subject=conv["subject"],
            content=conv["lead_message"],
            metadata_json=json.dumps({"demo_tag": DEMO_TAG, "thread_id": thread_id}),
            created_at=base_time,
        )
        db.add(inbound)
        total_messages += 1

        outbound = models.ConversationMessage(
            lead_id=lead.id,
            type="email_outbound",
            channel="gmail",
            direction="outbound",
            sender="ai",
            subject=f"Re: {conv['subject']}",
            content=conv["ai_response"],
            metadata_json=json.dumps({"demo_tag": DEMO_TAG, "thread_id": thread_id}),
            created_at=base_time + timedelta(minutes=2),
        )
        db.add(outbound)
        total_messages += 1

        if conv.get("follow_up"):
            lead_follow_up, ai_follow_up = conv["follow_up"]
            db.add(
                models.ConversationMessage(
                    lead_id=lead.id,
                    type="email_inbound",
                    channel="gmail",
                    direction="inbound",
                    sender="lead",
                    subject=f"Re: {conv['subject']}",
                    content=lead_follow_up,
                    metadata_json=json.dumps({"demo_tag": DEMO_TAG, "thread_id": thread_id}),
                    created_at=base_time + timedelta(hours=4),
                )
            )
            db.add(
                models.ConversationMessage(
                    lead_id=lead.id,
                    type="email_outbound",
                    channel="gmail",
                    direction="outbound",
                    sender="ai",
                    subject=f"Re: {conv['subject']}",
                    content=ai_follow_up,
                    metadata_json=json.dumps({"demo_tag": DEMO_TAG, "thread_id": thread_id}),
                    created_at=base_time + timedelta(hours=4, minutes=3),
                )
            )
            total_messages += 2

        print(f"  ✅ Conversation thread for {lead.name}")

    db.commit()
    return total_messages


def seed_appointments(db, lead_map):
    print("\nCreating appointments...")
    appointments_table = Table("appointments", MetaData(), autoload_with=db.bind)
    columns = {c.name for c in appointments_table.columns}

    lead_col = "lead_id" if "lead_id" in columns else None
    time_col = next((c for c in ("scheduled_time", "scheduled_datetime", "start_time", "appointment_time") if c in columns), None)
    end_col = next((c for c in ("end_time", "scheduled_end_time", "end_datetime") if c in columns), None)
    location_col = next((c for c in ("property_address", "address", "location", "title") if c in columns), None)
    notes_col = next((c for c in ("notes", "description", "summary" ) if c in columns), None)
    status_col = "status" if "status" in columns else None
    created_col = "created_at" if "created_at" in columns else None
    booking_col = next((c for c in ("cal_booking_id", "booking_id", "calendar_event_id") if c in columns), None)

    if not lead_col or not time_col or not location_col:
        print("  ⚠️ Appointments table shape is incompatible; skipped appointment seed")
        return 0

    count = 0
    for idx, item in enumerate(APPOINTMENTS_DATA, start=1):
        lead = lead_map.get(item["lead_email"])
        if not lead:
            continue

        payload = {
            lead_col: lead.id,
            time_col: item["start"],
            location_col: f"{item['title']} - {item['location']}",
        }
        if end_col:
            payload[end_col] = item["end"]
        if notes_col:
            payload[notes_col] = item["notes"]
        if status_col:
            payload[status_col] = item["status"]
        if created_col:
            payload[created_col] = item["start"] - timedelta(hours=22)
        if booking_col and item["status"] != "cancelled":
            payload[booking_col] = f"{DEMO_TAG}-apt-{idx:03d}"

        db.execute(appointments_table.insert().values(**payload))
        count += 1
        print(f"  ✅ Appointment for {lead.name} ({item['status']})")

    db.commit()
    return count


def seed_followups(db, lead_map):
    print("\nCreating follow-ups...")
    followup_cols = {c.name for c in models.FollowUp.__table__.columns}
    count = 0

    for item in FOLLOW_UPS_DATA:
        lead = lead_map.get(item["lead_email"])
        if not lead:
            continue

        payload = {
            "lead_id": lead.id,
            "follow_up_type": item["follow_up_type"],
            "stage": item["stage"],
            "status": item["status"],
            "scheduled_at": item["scheduled_at"],
            "message_template": f"{item['follow_up_type']}_template",
            "created_at": item["scheduled_at"] - timedelta(days=1),
            "updated_at": item["scheduled_at"] - timedelta(hours=6),
        }
        if "metadata_json" in followup_cols:
            payload["metadata_json"] = json.dumps({"demo_tag": DEMO_TAG})

        payload = {k: v for k, v in payload.items() if k in followup_cols}
        db.add(models.FollowUp(**payload))

        due_bucket = "UPCOMING"
        if item["scheduled_at"] < NOW:
            due_bucket = "OVERDUE" if item["scheduled_at"].date() < NOW.date() else "DUE TODAY"
        elif item["scheduled_at"].date() == NOW.date():
            due_bucket = "DUE TODAY"

        print(f"  ✅ {due_bucket} follow-up for {lead.name}")
        count += 1

    db.commit()
    return count


def validate_distribution() -> None:
    if len(LEADS_DATA) != 18:
        raise ValueError(f"Expected 18 leads, found {len(LEADS_DATA)}")

    temp_counts = Counter(item["temperature"] for item in LEADS_DATA)
    stage_counts = Counter(item["stage"] for item in LEADS_DATA)

    expected_temp = {"hot": 6, "warm": 8, "cold": 4}
    expected_stage = {
        "new_inquiry": 2,
        "qualified": 3,
        "viewing_scheduled": 2,
        "viewing_completed": 2,
        "offer_made": 2,
        "under_contract": 2,
        "closed_won": 1,
        "nurturing": 3,
        "lost": 1,
    }

    if temp_counts != expected_temp:
        raise ValueError(f"Temperature mix mismatch: {temp_counts} != {expected_temp}")
    if stage_counts != expected_stage:
        raise ValueError(f"Stage mix mismatch: {stage_counts} != {expected_stage}")



def seed_usa_demo_data():
    """Seed database with realistic USA demo data."""
    validate_distribution()
    init_db()

    print("🇺🇸 Seeding USA real estate demo data...")
    print(f"Demo tag: {DEMO_TAG}")

    with SessionLocal() as db:
        cleanup_existing_demo_data(db)
        lead_map = seed_leads(db)
        message_count = seed_conversations(db, lead_map)
        appointment_count = seed_appointments(db, lead_map)
        follow_up_count = seed_followups(db, lead_map)

    hot_count = sum(1 for l in LEADS_DATA if l["temperature"] == "hot")
    warm_count = sum(1 for l in LEADS_DATA if l["temperature"] == "warm")
    cold_count = sum(1 for l in LEADS_DATA if l["temperature"] == "cold")

    print("\n" + "=" * 70)
    print("USA DEMO DATA SEEDED SUCCESSFULLY")
    print("=" * 70)
    print(f"Total Leads: {len(LEADS_DATA)}")
    print(f"  Hot:  {hot_count} leads")
    print(f"  Warm: {warm_count} leads")
    print(f"  Cold: {cold_count} leads")
    print(f"Conversations: {message_count} messages")
    print(f"Appointments: {appointment_count}")
    print(f"Follow-ups: {follow_up_count}")
    print("=" * 70)


if __name__ == "__main__":
    seed_usa_demo_data()
