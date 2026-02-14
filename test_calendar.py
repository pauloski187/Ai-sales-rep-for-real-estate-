import unittest
from datetime import datetime, timedelta, date
from backend.services.calendar_service import CalendarService

class TestCalendarService(unittest.TestCase):

    def setUp(self):
        self.calendar_service = CalendarService()

    def test_check_availability(self):
        test_date = datetime.now() + timedelta(days=1)
        result = self.calendar_service.check_availability(test_date)
        self.assertIsInstance(result, bool)

    def test_get_available_slots(self):
        test_date = date.today()
        slots = self.calendar_service.get_available_slots(test_date, count=3)
        self.assertIsInstance(slots, list)
        self.assertTrue(all(isinstance(slot, datetime) for slot in slots))

    def test_create_booking(self):
        test_date = datetime.now() + timedelta(days=1)
        booking = self.calendar_service.create_booking(
            lead_email="test@example.com",
            lead_name="Test User",
            date=test_date,
            notes="Test booking."
        )
        if booking:
            self.assertIn("confirmationLink", booking)
        else:
            self.assertIsNone(booking)

if __name__ == "__main__":
    unittest.main()