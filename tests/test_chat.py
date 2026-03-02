import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:///./test_realtyflow_chat.db"
os.environ["GROQ_API_KEY"] = ""

from fastapi.testclient import TestClient

from backend.database.connection import SessionLocal
from backend.database.models import Lead
from backend.main import app


def test_chat_creates_or_updates_lead():
    client = TestClient(app)

    payload = {
        "session_id": "session-test-1",
        "message": "Hi, my name is Bella Jones, email bella@example.com, budget is 500k and I am pre-approved.",
    }
    response = client.post("/api/chat", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert data["session_id"] == payload["session_id"]
    assert isinstance(data["response"], str) and data["response"]

    db = SessionLocal()
    try:
        lead = db.query(Lead).filter(Lead.email == "bella@example.com").first()
        assert lead is not None
        assert lead.source_session_id == payload["session_id"]
    finally:
        db.close()

    db_path = Path("test_realtyflow_chat.db")
    if db_path.exists():
        db_path.unlink()
