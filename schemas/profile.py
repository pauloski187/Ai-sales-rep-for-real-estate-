from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

from pydantic import BaseModel, EmailStr, ConfigDict


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    title: Optional[str] = None
    license_number: Optional[str] = None
    agency_name: Optional[str] = None
    photo_url: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    office_phone: Optional[str] = None
    whatsapp: Optional[str] = None
    linkedin_url: Optional[str] = None
    instagram_url: Optional[str] = None
    twitter_url: Optional[str] = None
    facebook_url: Optional[str] = None
    bio: Optional[str] = None


class AISettingsUpdate(BaseModel):
    response_style: Optional[str] = "friendly"
    include_photo: Optional[bool] = True
    include_social: Optional[bool] = True
    include_license: Optional[bool] = True
    response_timing: Optional[str] = "immediate"
    language: Optional[str] = "en"


class NotificationSettingsUpdate(BaseModel):
    hot_leads: Optional[bool] = True
    appointments: Optional[bool] = True
    all_inquiries: Optional[bool] = False
    ai_failures: Optional[bool] = True
    daily_summary: Optional[bool] = True
    daily_summary_time: Optional[str] = "18:00"


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    title: str
    license_number: Optional[str] = None
    agency_name: Optional[str] = None
    photo_url: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    office_phone: Optional[str] = None
    whatsapp: Optional[str] = None
    linkedin_url: Optional[str] = None
    instagram_url: Optional[str] = None
    twitter_url: Optional[str] = None
    facebook_url: Optional[str] = None
    bio: Optional[str] = None
    ai_settings: Dict
    notification_settings: Dict
    created_at: datetime
    updated_at: datetime

