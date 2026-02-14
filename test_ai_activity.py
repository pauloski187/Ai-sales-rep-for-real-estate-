"""API checks for analytics lead sources and AI activity queue endpoints.

Run:
    python -m backend.test_ai_activity
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "sqlite:///./ai_activity_bootstrap.db")

from backend.main import app
from backend.database.connection import Base, get_db
from backend.database import models


TEST_DB_URL = "sqlite:///./ai_activity_test_runtime.db"
engine = create_engine(TEST_DB_URL)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _override_get_db() -> Generator:
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _setup_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        db.query(models.AIAction).delete()
        db.query(models.Lead).delete()
        db.commit()

        lead1 = models.Lead(
            name="Lead Website",
            email="lead1@example.com",
            source_channel=models.SourceChannelEnum.WEBSITE,
            created_at=datetime.utcnow() - timedelta(days=2),
        )
        lead2 = models.Lead(
            name="Lead Gmail",
            email="lead2@example.com",
            source_channel=models.SourceChannelEnum.GMAIL,
            created_at=datetime.utcnow() - timedelta(days=5),
        )
        lead3 = models.Lead(
            name="Lead Old",
            email="lead3@example.com",
            source_channel=models.SourceChannelEnum.GMAIL,
            created_at=datetime.utcnow() - timedelta(days=45),
        )
        db.add_all([lead1, lead2, lead3])
        db.commit()
        db.refresh(lead1)
        db.refresh(lead2)

        db.add_all(
            [
                models.AIAction(
                    lead_id=lead1.id,
                    action_type="email_reply",
                    description="Sent auto reply",
                    status="completed",
                    completed_time=datetime.utcnow() - timedelta(hours=1),
                ),
                models.AIAction(
                    lead_id=lead2.id,
                    action_type="follow_up_scheduled",
                    description="Scheduled a follow-up",
                    status="scheduled",
                    scheduled_time=datetime.utcnow() + timedelta(hours=2),
                ),
            ]
        )
        db.commit()
    finally:
        db.close()


def test_lead_sources_endpoint(client: TestClient) -> None:
    response = client.get("/api/lead-sources?period=30")
    assert response.status_code == 200, response.text

    payload = response.json()
    assert payload["period_days"] == 30
    assert isinstance(payload["sources"], list)

    counts = {entry["name"]: entry["count"] for entry in payload["sources"]}
    assert counts.get("website", 0) == 1
    assert counts.get("gmail", 0) == 1
    print("PASS: /api/lead-sources")


def test_ai_activity_endpoint(client: TestClient) -> None:
    response = client.get("/api/ai-activity?limit=10")
    assert response.status_code == 200, response.text

    payload = response.json()
    assert payload["count"] == 2
    assert isinstance(payload["activities"], list)
    assert payload["activities"][0]["action_type"] in {"email_reply", "follow_up_scheduled"}

    filtered = client.get("/api/ai-activity?status=completed")
    assert filtered.status_code == 200, filtered.text
    filtered_payload = filtered.json()
    assert filtered_payload["count"] == 1
    assert filtered_payload["activities"][0]["status"] == "completed"
    print("PASS: /api/ai-activity")


if __name__ == "__main__":
    _setup_db()
    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    test_lead_sources_endpoint(client)
    test_ai_activity_endpoint(client)

    print("All AI activity analytics checks passed.")
