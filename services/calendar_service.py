"""
Calendar Service for Cal.com Integration

This module provides functionality to:
1. Parse natural language dates and times
2. Create property viewing appointments via Cal.com API
3. Cancel existing bookings
4. Handle timezone conversions

The service integrates with Cal.com's booking API to automatically schedule
property showings when users request them via the chatbot.
"""

import requests
from datetime import datetime, timedelta, timezone, date
from typing import Optional, Dict, List
from backend.config import get_settings
import logging
from dateutil import parser as date_parser
import re

logger = logging.getLogger(__name__)


class CalendarService:
    """Service to manage calendar bookings via Cal.com API."""

    def __init__(self):
        """
        Initialize the calendar service with Cal.com API credentials.

        Reads API key and event type ID from environment settings.
        Sets up authorization headers for API requests.
        """
        settings = get_settings()
        self.api_key = settings.cal_api_key
        self.event_type_id = settings.cal_event_type_id
        self.enabled = bool(self.api_key) and int(self.event_type_id or 0) > 0
        self.base_url = "https://api.cal.com/v1"
        self.v2_base_url = "https://api.cal.com/v2"
        self.cal_api_version = "2024-09-04"
        # Cal.com API accepts apiKey as query parameter or Bearer token in header
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-API-Key": self.api_key,  # Some endpoints may require this
        }
        self.v2_headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "cal-api-version": self.cal_api_version,
        }
        if self.enabled:
            logger.info("CalendarService initialized with Cal.com API (eventTypeId=%s)", self.event_type_id)
        else:
            logger.warning(
                "CalendarService disabled: set CAL_API_KEY and CAL_EVENT_TYPE_ID (current eventTypeId=%s)",
                self.event_type_id,
            )

    def parse_datetime(self, date_str: str, time_str: str) -> Optional[datetime]:
        """
        Parse natural language date and time strings into a datetime object.

        Handles multiple formats for dates:
        - "today" → today's date
        - "tomorrow" → tomorrow's date
        - "next Monday", "next Tuesday", etc. → next occurrence of that day
        - "January 15", "2/15" → specific date (assumes current year if not specified)

        Handles multiple formats for times:
        - "2 PM", "2:00 PM" (12-hour format with PM)
        - "10 AM", "10:00 AM" (12-hour format with AM)
        - "14:00", "10:30" (24-hour format)

        Args:
            date_str: Natural language date string (e.g., "tomorrow", "next Monday")
            time_str: Natural language time string (e.g., "2 PM", "14:30")

        Returns:
            datetime object if parsing successful, None otherwise
        """
        try:
            # Parse the date part
            date_lower = date_str.lower().strip()
            today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

            if date_lower == "today":
                parsed_date = today
            elif date_lower == "tomorrow":
                parsed_date = today + timedelta(days=1)
            elif date_lower.startswith("next ") or date_lower.startswith("this "):
                # Handle "next Monday"/"this Monday", etc.
                day_name = (
                    date_lower.replace("next ", "").replace("this ", "").strip()
                )
                day_map = {
                    "monday": 0,
                    "tuesday": 1,
                    "wednesday": 2,
                    "thursday": 3,
                    "friday": 4,
                    "saturday": 5,
                    "sunday": 6,
                }
                target_day = day_map.get(day_name.lower())

                if target_day is None:
                    logger.warning(f"Unknown day name: {day_name}")
                    return None

                # Calculate days until target occurrence.
                # For "this <day>", choose the next upcoming occurrence (or same day if later today).
                # For "next <day>", skip to the following week when needed.
                current_day = today.weekday()
                days_ahead = target_day - current_day
                if date_lower.startswith("next "):
                    if days_ahead <= 0:
                        days_ahead += 7
                else:
                    if days_ahead < 0:
                        days_ahead += 7
                if days_ahead < 0:
                    days_ahead += 7
                parsed_date = today + timedelta(days=days_ahead)
            else:
                # Try to parse as a specific date (e.g., "January 15", "2/15")
                try:
                    # Add current year if not specified
                    if not any(char.isdigit() for char in date_str[-4:]):
                        date_str_with_year = f"{date_str} {today.year}"
                    else:
                        date_str_with_year = date_str
                    parsed_date = date_parser.parse(date_str_with_year)
                except Exception:
                    logger.warning(f"Could not parse date: {date_str}")
                    return None

            # Parse the time part
            time_lower = time_str.lower().strip()

            # Handle 12-hour format with AM/PM
            am_pm_match = re.match(
                r"(\d{1,2}):?(\d{2})?\s*(am|pm)", time_lower
            )
            if am_pm_match:
                hour = int(am_pm_match.group(1))
                minute = int(am_pm_match.group(2)) if am_pm_match.group(2) else 0
                am_pm = am_pm_match.group(3)

                # Handle 12-hour to 24-hour conversion
                if am_pm == "pm":
                    if hour != 12:
                        hour += 12
                elif am_pm == "am":
                    if hour == 12:
                        hour = 0

                return parsed_date.replace(hour=hour, minute=minute, second=0)

            # Handle 24-hour format
            time_24h_match = re.match(r"(\d{1,2}):?(\d{2})?", time_lower)
            if time_24h_match:
                hour = int(time_24h_match.group(1))
                minute = int(time_24h_match.group(2)) if time_24h_match.group(2) else 0
                return parsed_date.replace(hour=hour, minute=minute, second=0)

            logger.warning(f"Could not parse time: {time_str}")
            return None

        except Exception as e:
            logger.error(f"Error parsing datetime - date: {date_str}, time: {time_str}, error: {e}")
            return None

    def check_availability(self, date: datetime, duration_minutes: int = 60) -> bool:
        """
        Check if a specific time slot is available.

        Args:
            date (datetime): The start time of the slot to check.
            duration_minutes (int): Duration of the slot in minutes.

        Returns:
            bool: True if available, False if conflict.
        """
        if not self.enabled:
            return False
        try:
            # Cal.com v2 slots endpoint returns available slots by date.
            # We query the requested day (and next day boundary) and match exact start time.
            day_start = date.date().isoformat()
            day_end = (date.date() + timedelta(days=1)).isoformat()
            target_utc = date.astimezone(timezone.utc).replace(second=0, microsecond=0)

            url = f"{self.v2_base_url}/slots"
            params = {
                "eventTypeId": self.event_type_id,
                "start": day_start,
                "end": day_end,
                "timeZone": "UTC",
            }
            response = requests.get(url, headers=self.v2_headers, params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            logger.info(
                "Cal.com availability response | status=%s | eventTypeId=%s | params=%s | body=%s",
                response.status_code,
                self.event_type_id,
                params,
                payload,
            )
            day_slots = payload.get("data", {})

            for slots in day_slots.values():
                for slot in slots or []:
                    raw_start = slot.get("start")
                    if not raw_start:
                        continue
                    slot_start = datetime.fromisoformat(raw_start.replace("Z", "+00:00")).replace(second=0, microsecond=0)
                    if slot_start == target_utc:
                        return True
            return False
        except Exception as e:
            logger.error(
                "Failed to check availability for eventTypeId=%s, target=%s: %s",
                self.event_type_id,
                date.isoformat(),
                e,
            )
            return False

    def get_available_slots(self, date: date, count: int = 3) -> List[datetime]:
        """
        Get the next available time slots after a given date.

        Args:
            date (date): The date to start searching from.
            count (int): Number of slots to retrieve.

        Returns:
            List[datetime]: List of available time slots.
        """
        if not self.enabled:
            return []
        try:
            start_date = date.isoformat()
            end_date = (date + timedelta(days=14)).isoformat()
            url = f"{self.v2_base_url}/slots"
            params = {
                "eventTypeId": self.event_type_id,
                "start": start_date,
                "end": end_date,
                "timeZone": "UTC",
            }
            response = requests.get(url, headers=self.v2_headers, params=params, timeout=10)
            response.raise_for_status()
            payload = response.json()
            day_slots = payload.get("data", {})

            slots: List[datetime] = []
            for day in sorted(day_slots.keys()):
                for slot in day_slots.get(day, []) or []:
                    raw_start = slot.get("start")
                    if not raw_start:
                        continue
                    slots.append(datetime.fromisoformat(raw_start.replace("Z", "+00:00")))
                    if len(slots) >= count:
                        return slots
            return slots
        except Exception as e:
            logger.error(f"Failed to get available slots: {e}")
            return []

    def create_booking(
        self,
        name: str,
        email: str,
        start_time: datetime,
        property_address: str,
        phone: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Dict:
        """
        Create a property viewing booking via Cal.com API.

        The booking is created with a 30-minute duration (standard for property showings).
        All booking details are stored in Cal.com and synced to the database.

        Args:
            name: Client's full name
            email: Client's email address
            start_time: datetime object for the appointment start time
            property_address: Full address of the property to view
            phone: Client's phone number (optional)
            notes: Additional notes about the booking (optional)

        Returns:
            Dictionary with booking details if successful:
            {
                "success": True,
                "booking_id": int,
                "booking_uid": str,
                "start_time": ISO 8601 datetime string,
                "end_time": ISO 8601 datetime string,
                "property_address": str,
                "calendar_event_id": str (same as uid)
            }
            Or error dictionary if failed:
            {
                "success": False,
                "error": str
            }
        """
        if not self.enabled:
            return {"success": False, "error": "Cal.com not configured. Set CAL_API_KEY and CAL_EVENT_TYPE_ID."}
        try:
            # Format times as ISO 8601 strings
            start_iso = start_time.isoformat()
            end_time = start_time + timedelta(minutes=30)
            end_iso = end_time.isoformat()

            # Build the request payload
            # Cal.com API requires both responses and metadata
            payload = {
                "eventTypeId": self.event_type_id,
                "start": start_iso,
                "timeZone": "UTC",
                "language": "en",
                "responses": {
                    "name": name,
                    "email": email,
                },
                "metadata": {
                    "property_address": property_address,
                    "phone": phone or "",
                    "notes": notes or "Property showing booked via AI chatbot",
                },
            }

            logger.info(f"Creating Cal.com booking for {name} ({email}) on {start_iso}")
            logger.info(f"Event Type ID: {self.event_type_id}")
            logger.info(f"Payload: {payload}")

            # Send POST request to Cal.com API
            # Try with apiKey as query parameter (some Cal.com API versions require this)
            response = requests.post(
                f"{self.base_url}/bookings?apiKey={self.api_key}",
                headers=self.headers,
                json=payload,
                timeout=10,
            )
            logger.info(
                "Cal.com booking response | status=%s | body=%s",
                response.status_code,
                response.text,
            )

            if response.status_code in [200, 201]:
                booking_data = response.json()
                logger.info(
                    f"Booking created successfully: {booking_data.get('uid', 'unknown')}"
                )

                return {
                    "success": True,
                    "booking_id": booking_data.get("id"),
                    "booking_uid": booking_data.get("uid"),
                    "start_time": start_iso,
                    "end_time": end_iso,
                    "property_address": property_address,
                    "calendar_event_id": booking_data.get("uid"),
                }
            else:
                error_data = {}
                error_msg = ""
                try:
                    error_data = response.json() if response.text else {}
                    error_msg = error_data.get("message", response.text)
                except Exception:
                    error_msg = response.text or f"HTTP {response.status_code}"
                logger.error(f"Cal.com API error: {error_msg}")
                logger.error(f"Full error response: {error_data}")
                logger.error(f"Response status: {response.status_code}")

                return {
                    "success": False,
                    "error": f"Failed to create booking: {error_msg}",
                }

        except requests.exceptions.Timeout:
            error_msg = "Booking request timed out. Please try again."
            logger.error(f"Cal.com timeout: {error_msg}")
            return {"success": False, "error": error_msg}

        except requests.exceptions.RequestException as e:
            error_msg = f"Network error while creating booking: {str(e)}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}

        except Exception as e:
            error_msg = f"Unexpected error creating booking: {str(e)}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}

    def cancel_booking(
        self, booking_uid: str, reason: str = "Cancelled by client"
    ) -> Dict:
        """
        Cancel an existing booking via Cal.com API.

        Args:
            booking_uid: The unique identifier of the booking to cancel
            reason: Cancellation reason (optional)

        Returns:
            Dictionary with success/error status:
            {
                "success": True,
                "message": "Booking cancelled successfully"
            }
            Or:
            {
                "success": False,
                "error": str
            }
        """
        try:
            payload = {
                "uid": booking_uid,
                "cancellationReason": reason,
            }

            logger.info(f"Cancelling Cal.com booking: {booking_uid}")

            response = requests.delete(
                f"{self.base_url}/bookings/{booking_uid}?apiKey={self.api_key}",
                headers=self.headers,
                json=payload,
                timeout=10,
            )

            if response.status_code in [200, 204]:
                logger.info(f"Booking cancelled successfully: {booking_uid}")
                return {
                    "success": True,
                    "message": "Booking cancelled successfully",
                }
            else:
                error_msg = (
                    response.json().get("message", response.text)
                    if response.text
                    else f"HTTP {response.status_code}"
                )
                logger.error(f"Failed to cancel booking: {error_msg}")

                return {
                    "success": False,
                    "error": f"Failed to cancel booking: {error_msg}",
                }

        except Exception as e:
            error_msg = f"Error cancelling booking: {str(e)}"
            logger.error(error_msg)
            return {"success": False, "error": error_msg}
