from collections.abc import Generator
from datetime import datetime, timedelta
import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from backend.config import get_settings

settings = get_settings()

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
LOGGER = logging.getLogger(__name__)
DEFAULT_DEMO_TAG = "demo_usa_dayinlife_2026w07"
DEMO_LEAD_TEMPLATES = [
    ("Maya Thompson", "maya.thompson@example.com", "555-101-1001", "hot"),
    ("Liam Carter", "liam.carter@example.com", "555-101-1002", "warm"),
    ("Olivia Bennett", "olivia.bennett@example.com", "555-101-1003", "hot"),
    ("Noah Hayes", "noah.hayes@example.com", "555-101-1004", "cold"),
    ("Emma Brooks", "emma.brooks@example.com", "555-101-1005", "warm"),
    ("James Reed", "james.reed@example.com", "555-101-1006", "hot"),
    ("Sophia Clark", "sophia.clark@example.com", "555-101-1007", "warm"),
    ("Benjamin Scott", "ben.scott@example.com", "555-101-1008", "cold"),
    ("Ava Flores", "ava.flores@example.com", "555-101-1009", "warm"),
    ("Lucas Simmons", "lucas.simmons@example.com", "555-101-1010", "hot"),
    ("Isabella Price", "isabella.price@example.com", "555-101-1011", "warm"),
    ("Mason Perry", "mason.perry@example.com", "555-101-1012", "cold"),
    ("Mia Foster", "mia.foster@example.com", "555-101-1013", "warm"),
    ("Ethan Ross", "ethan.ross@example.com", "555-101-1014", "hot"),
    ("Charlotte Diaz", "charlotte.diaz@example.com", "555-101-1015", "cold"),
    ("Logan Ward", "logan.ward@example.com", "555-101-1016", "cold"),
    ("Amelia Cox", "amelia.cox@example.com", "555-101-1017", "hot"),
    ("Henry Bell", "henry.bell@example.com", "555-101-1018", "warm"),
]


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from backend.database import models  # noqa: F401

    _log_db_connection_status()
    Base.metadata.create_all(bind=engine)
    _ensure_schema_compat()
    _ensure_demo_seed_data()


def _log_db_connection_status() -> None:
    safe_url = settings.DATABASE_URL
    if "@" in safe_url:
        safe_url = f"...@{safe_url.split('@', 1)[1]}"

    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        LOGGER.info("Connected to database: %s", safe_url)
    except Exception:
        LOGGER.exception("Database connection check failed for %s", safe_url)
        raise


def _ensure_schema_compat() -> None:
    """
    Backfill columns for existing deployments where tables predate newer models.
    This prevents runtime 500s from missing-column errors during read queries.
    """
    required_columns = {
        "leads": [
            ("budget_min", "INTEGER"),
            ("budget_max", "INTEGER"),
            ("timeline", "VARCHAR(64)"),
            ("lead_score", "INTEGER DEFAULT 0"),
            ("source", "VARCHAR(50) DEFAULT 'website'"),
            ("source_session_id", "VARCHAR(255)"),
            ("temperature", "VARCHAR(16)"),
            ("created_at", "TIMESTAMP"),
            ("updated_at", "TIMESTAMP"),
            ("pre_approved", "BOOLEAN"),
            ("preferred_neighborhoods", "TEXT"),
            ("bedrooms", "INTEGER"),
            ("must_have_features", "TEXT"),
            ("status", "VARCHAR(32)"),
            ("qualification_status", "VARCHAR(64)"),
            ("source_channel", "VARCHAR(32)"),
            ("source_identifier", "VARCHAR(255)"),
            ("current_stage", "VARCHAR(64)"),
            ("notes", "TEXT"),
            ("stage_changed_at", "TIMESTAMP"),
            ("last_contact_at", "TIMESTAMP"),
            ("next_follow_up_at", "TIMESTAMP"),
        ],
        "conversations": [
            ("role", "VARCHAR(20)"),
            ("message", "TEXT"),
            ("messages", "TEXT"),
            ("updated_at", "TIMESTAMP"),
        ],
        "appointments": [
            ("property_id", "VARCHAR(64)"),
            ("cal_booking_id", "VARCHAR(255)"),
            ("status", "VARCHAR(32)"),
            ("created_at", "TIMESTAMP"),
        ],
        "follow_ups": [
            ("follow_up_type", "VARCHAR(64)"),
            ("stage", "VARCHAR(64)"),
            ("status", "VARCHAR(32)"),
            ("scheduled_at", "TIMESTAMP"),
            ("sent_at", "TIMESTAMP"),
            ("message_template", "VARCHAR(128)"),
            ("metadata_json", "TEXT"),
            ("created_at", "TIMESTAMP"),
            ("updated_at", "TIMESTAMP"),
        ],
        "conversation_messages": [
            ("type", "VARCHAR(32)"),
            ("channel", "VARCHAR(32)"),
            ("direction", "VARCHAR(16)"),
            ("sender", "VARCHAR(64)"),
            ("subject", "VARCHAR(255)"),
            ("content", "TEXT"),
            ("metadata_json", "TEXT"),
            ("created_at", "TIMESTAMP"),
        ],
    }

    try:
        inspector = inspect(engine)
        table_names = set(inspector.get_table_names())
        with engine.begin() as conn:
            for table, cols in required_columns.items():
                if table not in table_names:
                    continue
                existing = {c["name"] for c in inspector.get_columns(table)}
                for col_name, col_type in cols:
                    if col_name in existing:
                        continue
                    stmt = f'ALTER TABLE "{table}" ADD COLUMN "{col_name}" {col_type}'
                    conn.execute(text(stmt))
                    LOGGER.info("Added missing column %s.%s", table, col_name)
    except Exception:
        LOGGER.exception("Schema compatibility patch failed; continuing startup")


def _ensure_demo_seed_data() -> None:
    seed_enabled = str(getattr(settings, "DEMO_AUTO_SEED", "true")).strip().lower() in {"1", "true", "yes"}
    if not seed_enabled:
        return

    try:
        from backend.database import models

        demo_tag = str(getattr(settings, "DEMO_DATA_TAG", DEFAULT_DEMO_TAG)).strip()
        target_count = len(DEMO_LEAD_TEMPLATES)
        with SessionLocal() as db:
            # Keep demo data deterministic and polished for showcase environments.
            lead_columns = {col.name for col in models.Lead.__table__.columns}
            logger = LOGGER
            logger.info(f"Lead table columns: {[c.name for c in models.Lead.__table__.columns]}")
            inspector = inspect(engine)
            db_lead_columns = {col["name"] for col in inspector.get_columns("leads")}
            LOGGER.info("Lead DB columns: %s", sorted(db_lead_columns))
            bedroom_key = next((k for k in ("bedrooms", "bedroom_count", "num_bedrooms", "bedrooms_needed") if k in lead_columns), None)
            score_key = "lead_score" if "lead_score" in lead_columns else "qualification_score" if "qualification_score" in lead_columns else None
            stage_key = "current_stage" if "current_stage" in lead_columns else "stage" if "stage" in lead_columns else None

            source_identifier_db = "source_identifier" in db_lead_columns
            source_channel_db = "source_channel" in db_lead_columns
            notes_db = "notes" in db_lead_columns

            source_identifier_col = getattr(models.Lead, "source_identifier", None) if "source_identifier" in lead_columns else None
            source_channel_col = getattr(models.Lead, "source_channel", None) if "source_channel" in lead_columns else None
            notes_col = getattr(models.Lead, "notes", None) if "notes" in lead_columns else None

            if source_identifier_db:
                if source_identifier_col is not None:
                    demo_ids = [
                        row.id
                        for row in db.query(models.Lead.id).filter(source_identifier_col.like(f"{demo_tag}:%")).all()
                    ]
                else:
                    rows = db.execute(
                        text('SELECT id FROM leads WHERE source_identifier LIKE :pattern'),
                        {"pattern": f"{demo_tag}:%"},
                    ).all()
                    demo_ids = [row[0] for row in rows]
            elif source_channel_db:
                if source_channel_col is not None:
                    demo_ids = [
                        row.id
                        for row in db.query(models.Lead.id).filter(source_channel_col == demo_tag).all()
                    ]
                else:
                    rows = db.execute(
                        text('SELECT id FROM leads WHERE source_channel = :tag'),
                        {"tag": demo_tag},
                    ).all()
                    demo_ids = [row[0] for row in rows]
            elif notes_db:
                if notes_col is not None:
                    demo_ids = [
                        row.id
                        for row in db.query(models.Lead.id).filter(notes_col.like(f"%{demo_tag}%")).all()
                    ]
                else:
                    rows = db.execute(
                        text('SELECT id FROM leads WHERE notes LIKE :pattern'),
                        {"pattern": f"%{demo_tag}%"},
                    ).all()
                    demo_ids = [row[0] for row in rows]
            else:
                LOGGER.warning("Skipping demo cleanup: no supported lead marker columns were found")
                demo_ids = []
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

            templates = DEMO_LEAD_TEMPLATES[:target_count]
            stage_mix = [
                "new_inquiry",
                "new_inquiry",
                "contacted",
                "contacted",
                "viewing_scheduled",
                "viewing_scheduled",
                "viewed",
                "viewed",
                "negotiation",
                "negotiation",
                "closed_won",
                "closed_lost",
                "contacted",
                "viewing_scheduled",
                "viewed",
                "negotiation",
                "new_inquiry",
                "contacted",
            ]
            for idx, (name, email, phone, status) in enumerate(templates, start=1):
                temp_enum = models.LeadTemperature(status)
                if status == "hot":
                    lead_score = 88
                    qualification = "fully_qualified"
                    pre_approved = True
                elif status == "warm":
                    lead_score = 66
                    qualification = "partially_qualified"
                    pre_approved = True
                else:
                    lead_score = 42
                    qualification = "unqualified"
                    pre_approved = False
                stage = stage_mix[(idx - 1) % len(stage_mix)]

                created_at = datetime.utcnow() - timedelta(days=idx // 3, hours=idx)
                lead_payload = {
                    "name": name,
                    "email": email,
                    "phone": phone,
                    "budget_min": 250000 + (idx * 10000),
                    "budget_max": 500000 + (idx * 15000),
                    "timeline": "30-60 days" if status != "cold" else "3-6 months",
                    "pre_approved": pre_approved,
                    "preferred_neighborhoods": '["Austin", "Round Rock"]' if idx % 2 else '["Cedar Park", "Leander"]',
                    "must_have_features": "Open kitchen, parking, near schools",
                    "source": "website",
                    "source_channel": "website",
                    "source_identifier": f"{demo_tag}:{idx}",
                    "status": status,
                    "temperature": temp_enum,
                    "qualification_status": qualification,
                    "notes": "Auto-seeded demo lead",
                    "created_at": created_at,
                    "updated_at": created_at,
                }
                if bedroom_key:
                    lead_payload[bedroom_key] = 2 + (idx % 3)
                if score_key:
                    lead_payload[score_key] = lead_score
                if stage_key:
                    lead_payload[stage_key] = stage

                db.add(
                    models.Lead(**{k: v for k, v in lead_payload.items() if k in lead_columns})
                )
            db.commit()

            # Seed related demo entities so pipeline/conversations/appointments/follow-ups
            # look realistic instead of showing leads-only data.
            try:
                from backend.database.seed_demo_conversations import seed_demo_conversations
                from backend.database.seed_demo_appointments import seed_demo_appointments
                from backend.database.seed_demo_followups import seed_demo_followups

                conv_count = seed_demo_conversations(db, demo_tag=demo_tag)
                appt_count = seed_demo_appointments(db, demo_tag=demo_tag)
                fu_count = seed_demo_followups(db, demo_tag=demo_tag)
                LOGGER.info(
                    "Demo related data seeded: conversations=%s appointments=%s followups=%s",
                    conv_count,
                    appt_count,
                    fu_count,
                )
            except Exception:
                LOGGER.exception("Demo related data seed failed; leads were still seeded")
    except Exception:
        LOGGER.exception("Demo lead seed failed; continuing startup")
