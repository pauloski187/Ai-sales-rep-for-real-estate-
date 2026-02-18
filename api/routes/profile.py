from __future__ import annotations

import base64
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from backend.database.connection import get_db
from backend.database import crud
from backend.schemas.profile import (
    AISettingsUpdate,
    NotificationSettingsUpdate,
    ProfileResponse,
    ProfileUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/profile", response_model=ProfileResponse)
def get_profile(db: Session = Depends(get_db)):
    """Get agent profile (auto-creates default on first access)."""
    try:
        return crud.get_agent_profile(db)
    except Exception as e:
        logger.error("Error fetching profile: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to fetch profile")


@router.put("/profile", response_model=ProfileResponse)
def update_profile(updates: ProfileUpdate, db: Session = Depends(get_db)):
    """Update agent profile information."""
    try:
        update_dict = updates.dict(exclude_unset=True)
        profile = crud.update_agent_profile(db, update_dict)
        logger.info("Profile updated: %s", sorted(update_dict.keys()))
        return profile
    except Exception as e:
        logger.error("Error updating profile: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update profile")


@router.post("/profile/photo")
async def upload_photo(
    request: Request,
    db: Session = Depends(get_db),
):
    """Upload profile photo from multipart file or JSON base64 data URL."""
    try:
        photo_url: str
        content_type = (request.headers.get("content-type") or "").lower()

        if "multipart/form-data" in content_type:
            form = await request.form()
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(status_code=400, detail="Multipart upload must include a file field")
            contents = await file.read()
            if not contents:
                raise HTTPException(status_code=400, detail="Empty file")

            file_content_type = (file.content_type or "image/png").lower()
            if not file_content_type.startswith("image/"):
                raise HTTPException(status_code=400, detail="Only image uploads are supported")

            subtype = file_content_type.split("/", 1)[1] if "/" in file_content_type else "png"
            base64_image = base64.b64encode(contents).decode("utf-8")
            photo_url = f"data:image/{subtype};base64,{base64_image}"
        else:
            payload = await request.json()
            raw = (payload or {}).get("photo")
            if not raw or not isinstance(raw, str):
                raise HTTPException(status_code=400, detail="Provide photo file or JSON {\"photo\": \"data:image/...\"}")
            if not raw.startswith("data:image/"):
                raise HTTPException(status_code=400, detail="photo must be an image data URL")
            photo_url = raw

        crud.update_profile_photo(db, photo_url)
        logger.info("Profile photo uploaded successfully")
        return {"photo_url": photo_url}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error uploading photo: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to upload photo")


@router.put("/profile/ai-settings")
def update_ai_settings(settings: AISettingsUpdate, db: Session = Depends(get_db)):
    """Update AI response settings."""
    try:
        settings_dict = settings.dict(exclude_unset=True)
        profile = crud.update_ai_settings(db, settings_dict)
        logger.info("AI settings updated: %s", settings_dict)
        return {"ai_settings": profile.ai_settings}
    except Exception as e:
        logger.error("Error updating AI settings: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update AI settings")


@router.put("/profile/notifications")
def update_notifications(settings: NotificationSettingsUpdate, db: Session = Depends(get_db)):
    """Update notification preferences."""
    try:
        settings_dict = settings.dict(exclude_unset=True)
        profile = crud.update_notification_settings(db, settings_dict)
        logger.info("Notification settings updated: %s", settings_dict)
        return {"notification_settings": profile.notification_settings}
    except Exception as e:
        logger.error("Error updating notification settings: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update notification settings")
