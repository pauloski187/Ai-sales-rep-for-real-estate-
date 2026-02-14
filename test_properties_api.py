"""Lightweight API checks for the JSON-backed Properties endpoints.

Run:
    python -m backend.test_properties_api
"""

from __future__ import annotations

import os
from typing import Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure imports that depend on DATABASE_URL have a valid default in dev.
os.environ.setdefault("DATABASE_URL", "sqlite:///./properties_api_test.db")

from backend.main import app
from backend.database.connection import get_db, Base
from backend.database import models


TEST_DB_URL = "sqlite:///./properties_api_test_runtime.db"
engine = create_engine(TEST_DB_URL)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _setup_db() -> None:
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        existing = db.query(models.Lead).filter(models.Lead.email == "match-test@example.com").first()
        if not existing:
            db.add(
                models.Lead(
                    name="Property Match Lead",
                    email="match-test@example.com",
                    phone="+1-555-222-1000",
                    budget_min=500000,
                    budget_max=750000,
                    bedrooms=3,
                    preferred_neighborhoods='["Cedar Park"]',
                    status=models.LeadStatus.WARM.value,
                    temperature=models.LeadStatus.WARM,
                    qualification_score=70,
                )
            )
            db.commit()
    finally:
        db.close()


def _override_get_db() -> Generator:
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_list_properties(client: TestClient) -> None:
    response = client.get("/api/properties")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert isinstance(payload, list), "Expected list response"
    assert len(payload) >= 20, "Expected existing properties.json demo data"
    print("PASS: list properties")


def test_get_single_property(client: TestClient) -> None:
    response = client.get("/api/properties/1")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["id"] == 1
    assert "title" in payload
    print("PASS: get single property")


def test_ai_insights(client: TestClient) -> None:
    response = client.get("/api/properties/1/insights")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "pricing_analysis" in payload
    assert "market_trends" in payload
    assert "recommendations" in payload
    print("PASS: property insights")


def test_lead_matching(client: TestClient) -> None:
    # Property id=3 in sample data is Austin/Cedar Park and should match seeded lead.
    response = client.get("/api/properties/3/matched-leads")
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "matched_leads" in payload
    assert isinstance(payload["matched_leads"], list)
    assert payload["matched_count"] >= 1, "Expected at least one seeded match"
    print("PASS: matched leads")


if __name__ == "__main__":
    _setup_db()
    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    test_list_properties(client)
    test_get_single_property(client)
    test_ai_insights(client)
    test_lead_matching(client)

    print("All properties API checks passed.")
