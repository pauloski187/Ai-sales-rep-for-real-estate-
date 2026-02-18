from collections.abc import Generator
from datetime import datetime
import logging

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from backend.config import get_settings

settings = get_settings()

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
LOGGER = logging.getLogger(__name__)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from backend.database import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_schema_compat()
    _ensure_demo_seed_data()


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
    """Seed lightweight demo leads so frontend demo pages are not empty."""
    seed_enabled = str(getattr(settings, "DEMO_AUTO_SEED", "true")).strip().lower() in {"1", "true", "yes"}
    if not seed_enabled:
        return

    try:
        from backend.database import models

        demo_tag = str(getattr(settings, "DEMO_DATA_TAG", "demo_usa_dayinlife_2026w07")).strip()
        target_count = int(str(getattr(settings, "DEMO_SEED_COUNT", "18")))
        with SessionLocal() as db:
            existing = db.query(text("count(*)")).select_from(models.Lead).scalar() or 0
            if existing >= target_count:
                return

            templates = [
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
                ("Logan Ward", "logan.ward@example.com", "555-101-1016", "warm"),
                ("Amelia Cox", "amelia.cox@example.com", "555-101-1017", "hot"),
                ("Henry Bell", "henry.bell@example.com", "555-101-1018", "warm"),
            ]

            for idx, (name, email, phone, status) in enumerate(templates[: max(target_count - existing, 0)], start=1):
                lead = models.Lead(
                    name=name,
                    email=email,
                    phone=phone,
                    budget_min=250000,
                    budget_max=650000,
                    timeline="30-60 days",
                    source="website",
                    source_channel="website",
                    source_identifier=f"{demo_tag}:{idx}",
                    status=status,
                    current_stage="new",
                    notes="Auto-seeded demo lead",
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                )
                db.add(lead)

            db.commit()
            LOGGER.info("Seeded demo leads to target count=%s", target_count)
    except Exception:
        LOGGER.exception("Demo lead seed failed; continuing startup")
