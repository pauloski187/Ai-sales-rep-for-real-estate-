from pydantic import BaseModel
from datetime import datetime

# Appointment schemas placeholder

class AppointmentCreate(BaseModel):
    lead_id: int
    property_address: str
    scheduled_time: datetime
    cal_booking_id: str
    status: str
    reminder_24h_sent: bool = False
    reminder_1h_sent: bool = False

class AppointmentResponse(AppointmentCreate):
    id: int

    class Config:
        orm_mode = True
