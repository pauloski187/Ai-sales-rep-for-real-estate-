from datetime import datetime

from pydantic import BaseModel, Field


class AppointmentCreate(BaseModel):
    lead_id: int
    property_address: str = Field(min_length=3, max_length=255)
    scheduled_time: datetime
    property_id: str | None = None


class AppointmentResponse(BaseModel):
    id: int
    lead_id: int
    lead_name: str | None = None
    property_address: str
    scheduled_time: datetime
    property_id: str | None
    cal_booking_id: str | None
    status: str
    created_at: datetime
