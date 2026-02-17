"""
Property Showing Booking Tool

This module provides a LangChain-compatible tool for booking property viewings.
It allows the AI agent to automatically schedule appointments with Cal.com
and persist them to the database.

The booking tool handles:
1. Parsing natural language dates and times
2. Creating Cal.com bookings
3. Storing appointment records in the database
4. Linking appointments to lead records
"""

from langchain_core.tools import tool
from backend.services.calendar_service import CalendarService
from backend.database import crud
from backend.database.connection import SessionLocal
from backend.database.models import Appointment
from datetime import datetime
import json
import logging

logger = logging.getLogger(__name__)


def book_showing(
    name: str,
    email: str,
    phone: str = "",
    date: str = "",
    time: str = "",
    property_address: str = "",
) -> str:
    """
    Internal implementation: Books a property showing appointment.

    This function orchestrates the booking process:
    1. Parses natural language date/time into a datetime object
    2. Creates a booking via Cal.com API
    3. Stores the appointment in the database
    4. Links the appointment to the lead record

    Args:
        name: Client's full name
        email: Client's email address
        phone: Client's phone number (optional)
        date: Natural language date (e.g., "tomorrow", "next Monday")
        time: Natural language time (e.g., "2 PM", "14:00")
        property_address: Full address of the property

    Returns:
        String confirmation message with booking details, or error message
    """
    db = None
    try:
        # Validate required fields
        if not all([name, email, date, time, property_address]):
            missing = []
            if not name:
                missing.append("name")
            if not email:
                missing.append("email")
            if not date:
                missing.append("date")
            if not time:
                missing.append("time")
            if not property_address:
                missing.append("property_address")
            return f"Cannot book: Missing required information: {', '.join(missing)}. Please provide all details."

        logger.info(f"Booking request: {name} ({email}) for {property_address} on {date} at {time}")

        # Initialize calendar service
        calendar = CalendarService()

        # Parse date and time
        parsed_datetime = calendar.parse_datetime(date, time)
        if not parsed_datetime:
            return f"I couldn't understand the date/time you provided. Please use formats like: 'tomorrow at 2 PM', 'next Monday at 10 AM', or 'January 15 at 3:30 PM'."

        # Ensure the datetime is in the future
        if parsed_datetime < datetime.now():
            return f"The date/time you provided ({parsed_datetime.strftime('%B %d at %I:%M %p')}) is in the past. Please choose a future date/time."

        # Check slot availability before attempting to create a Cal.com booking.
        # Fallback behavior: even if availability says False (or check is stale),
        # still attempt booking and let Cal.com be the source of truth.
        is_available = calendar.check_availability(parsed_datetime, duration_minutes=30)
        logger.info("Availability check for %s: %s", parsed_datetime.isoformat(), is_available)
        if not is_available:
            logger.warning(
                "Availability check returned False for %s; attempting booking anyway.",
                parsed_datetime.isoformat(),
            )

        # Create the booking via Cal.com
        booking_result = calendar.create_booking(
            name=name,
            email=email,
            start_time=parsed_datetime,
            property_address=property_address,
            phone=phone or None,
            notes=f"Property showing booked via AI chatbot",
        )

        if not booking_result["success"]:
            error_msg = booking_result.get("error", "Unknown error")
            logger.error(f"Booking failed: {error_msg}")
            if not is_available:
                alternatives = calendar.get_available_slots(parsed_datetime.date(), count=3)
                if alternatives:
                    alt_lines = "\n".join(
                        f"- {slot.strftime('%A, %B %d at %I:%M %p')}" for slot in alternatives
                    )
                    return (
                        f"I couldn't confirm that slot ({parsed_datetime.strftime('%A, %B %d at %I:%M %p')}).\n"
                        f"Here are the next available times:\n{alt_lines}\n"
                        "Reply with one of these times and I will book it for you."
                    )
            return f"I wasn't able to book the appointment: {error_msg}. Please try again or contact us directly."

        # Successfully created Cal.com booking
        booking_uid = booking_result["booking_uid"]
        start_time_str = parsed_datetime.strftime("%A, %B %d at %I:%M %p")

        logger.info(f"Cal.com booking created: {booking_uid}")

        # Now save to database
        db = SessionLocal()
        try:
            # Find the lead by email
            lead = crud.get_lead_by_email(db, email)

            if lead:
                logger.info(f"Found lead: {lead.id} for email {email}")
                lead_id = lead.id
            else:
                logger.warning(f"No lead found for email {email}, creating new lead")
                # Create a new lead record
                lead_data = {
                    "name": name,
                    "email": email,
                    "phone": phone or None,
                    "status": "hot",  # Hot lead - already engaged enough to book
                    "notes": f"Automatically created from booking request",
                }
                lead = crud.create_lead(db, **lead_data)
                lead_id = lead.id
                logger.info(f"Created new lead: {lead_id}")

            # Create appointment record
            appointment_data = {
                "lead_id": lead_id,
                "property_address": property_address,
                # Match Appointment model + existing CRUD expectations.
                "scheduled_time": parsed_datetime,
                "cal_booking_id": booking_uid,
                "status": "scheduled",
            }
            appointment = crud.create_appointment(db, **appointment_data)
            logger.info(f"Created appointment: {appointment.id}")

            # Commit changes
            db.commit()

        except Exception as db_error:
            logger.error(f"Database error during booking: {db_error}")
            db.rollback()
            # Still consider the booking a success since Cal.com created it
            logger.warning("Cal.com booking created but database save failed")
            return f"Your appointment for {property_address} on {start_time_str} has been scheduled! However, there was a minor issue saving to our system. We'll confirm the details via email to {email}."

        # Success response
        confirmation_msg = (
            f"✅ Perfect! I've booked your property showing:\n\n"
            f"📍 **Property:** {property_address}\n"
            f"📅 **Date & Time:** {start_time_str}\n"
            f"👤 **Name:** {name}\n"
            f"📧 **Email:** {email}\n"
            f"{'📱 **Phone:** ' + phone if phone else ''}\n\n"
            f"A confirmation email will be sent to {email} shortly. "
            f"The property agent will reach out to confirm or provide access details. "
            f"If you need to reschedule, just let me know!"
        )

        logger.info(f"Booking completed successfully for {email}")
        return confirmation_msg

    except Exception as e:
        logger.error(f"Unexpected error during booking: {str(e)}", exc_info=True)
        return f"An unexpected error occurred while booking your appointment. Please try again or contact us directly."

    finally:
        if db:
            db.close()


# Create the LangChain Tool using the decorator
@tool(parse_docstring=True)
def book_property_showing(name: str, email: str, date: str, time: str, property_address: str, phone: str = "") -> str:
    """Book a property showing appointment.
    
    Use this to schedule a property viewing for a client. Requires client name, email, property address, date, and time.
    
    Args:
        name: The client's full name
        email: The client's email address
        date: Date for showing (e.g., tomorrow, next Friday, January 15)
        time: Time for showing (e.g., 2 PM, 10:30 AM)
        property_address: Address of the property to show
        phone: Client's phone number (optional)
    
    Returns:
        Confirmation message with booking details or error message
    """
    return book_showing(
        name=name,
        email=email,
        phone=phone,
        date=date,
        time=time,
        property_address=property_address
    )


# Export the tool
booking_tool = book_property_showing
