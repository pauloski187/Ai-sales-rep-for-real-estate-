from datetime import datetime

import httpx
from dateutil import parser as date_parser

from backend.config import get_settings
from backend.utils.logger import get_logger

logger = get_logger(__name__)


class CalendarService:
    def __init__(self):
        settings = get_settings()
        self.api_key = getattr(settings, "cal_api_key", None) or settings.CAL_API_KEY
        self.event_type_id = settings.CAL_EVENT_TYPE_ID
        self.timezone = settings.CAL_TIMEZONE
        self.base_url = "https://api.cal.com/v1"
        logger.info("Cal.com API Key present: %s", bool(self.api_key))
        logger.info(
            "Cal.com API Key first 10 chars: %s",
            self.api_key[:10] if self.api_key else "None",
        )

    @property
    def enabled(self) -> bool:
        return bool(self.api_key and self.event_type_id)

    def parse_datetime(self, when_text: str) -> datetime:
        return date_parser.parse(when_text)

    def create_booking(self, *, name: str, email: str, start_time: datetime, property_address: str, phone: str | None = None) -> dict:
        if not self.enabled:
            return {"success": False, "error": "Calendar integration is not configured."}

        payload = {
            "eventTypeId": self.event_type_id,
            "start": start_time.isoformat(),
            "timeZone": self.timezone,
            "language": "en",
            "responses": {"name": name, "email": email},
            "metadata": {"property_address": property_address, "phone": phone or ""},
        }
        params = {"apiKey": self.api_key}

        try:
            with httpx.Client(timeout=20.0) as client:
                response = client.post(f"{self.base_url}/bookings", json=payload, params=params)
            data = response.json()
            if response.status_code >= 400:
                return {"success": False, "error": data.get("message", "Booking failed")}

            booking_id = str(data.get("booking", {}).get("uid") or data.get("uid") or "")
            return {"success": True, "booking_id": booking_id, "raw": data}
        except Exception as exc:
            return {"success": False, "error": str(exc)}
