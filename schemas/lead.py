from datetime import datetime

from pydantic import BaseModel, Field


class LeadBase(BaseModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    budget_min: int | None = None
    budget_max: int | None = None
    timeline: str | None = None
    pre_approved: bool | None = None
    bedrooms: int | None = None
    must_have_features: str | None = None
    qualification_status: str | None = None
    current_stage: str | None = None
    notes: str | None = None
    stage_changed_at: datetime | None = None
    last_contact_at: datetime | None = None
    preferred_neighborhoods: list[str] = Field(default_factory=list)


class LeadCreate(LeadBase):
    source_session_id: str | None = None


class LeadResponse(LeadBase):
    id: int
    lead_score: int
    temperature: str
    source: str
    source_session_id: str | None
    created_at: datetime
    updated_at: datetime
