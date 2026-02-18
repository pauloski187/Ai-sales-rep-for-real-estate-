from collections.abc import Generator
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


def _ensure_schema_compat() -> None:
    """
    Backfill columns for existing deployments where tables predate newer models.
    This prevents runtime 500s from missing-column errors during read queries.
    """
    required_columns = {
        "leads": [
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
