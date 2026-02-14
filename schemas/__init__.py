"""Pydantic schemas package"""

from .chat import ChatRequest, ChatResponse
from .lead import LeadCreate, LeadOut
from .appointment import AppointmentCreate, AppointmentOut

__all__ = ["ChatRequest", "ChatResponse", "LeadCreate", "LeadOut", "AppointmentCreate", "AppointmentOut"]
