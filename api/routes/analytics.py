from datetime import datetime, timedelta
from typing import Dict, List
import logging

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.api.demo_filters import apply_lead_demo_filter, should_filter_demo
from backend.database import models
from backend.database.connection import get_db

logger = logging.getLogger(__name__)
router = APIRouter()


def _lead_query(db: Session):
    return db.query(models.Lead)


def _rollback_if_needed(db: Session) -> None:
    try:
        db.rollback()
    except Exception:
        pass


class LeadSource(BaseModel):
    """Single source segment for lead-source donut/pie chart visualizations."""

    name: str
    value: int
    percentage: float


class LeadSourcesResponse(BaseModel):
    """Response wrapper for lead-source chart data and total lead volume."""

    sources: List[LeadSource]
    total: int


class Activity(BaseModel):
    """Normalized activity item rendered in the AI activity feed."""

    id: int
    type: str
    title: str
    description: str
    status: str
    timestamp: datetime


class AIActivityResponse(BaseModel):
    """Response model for recent AI and CRM activity timeline items."""

    activities: List[Activity]


class DashboardStats(BaseModel):
    """Top-level KPI cards for the dashboard overview section."""

    total_leads: int
    hot_leads: int
    warm_leads: int
    cold_leads: int
    new_leads_today: int
    new_leads_week: int
    total_appointments: int
    upcoming_appointments: int
    conversion_rate: float


@router.get("/lead-sources", response_model=LeadSourcesResponse)
async def get_lead_sources(
    period: int = Query(30, ge=1, le=3650, description="Days to look back"),
    demo_only: bool = Query(True, description="Return only demo-tagged data"),
    db: Session = Depends(get_db),
):
    """Return lead-source breakdown for charts.

    Source tracking is not finalized yet, so this endpoint currently returns
    realistic mock buckets sized to the actual total lead count.
    """
    try:
        cutoff_date = datetime.utcnow() - timedelta(days=period)
        lead_query = apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only)
        total_leads = lead_query.filter(models.Lead.created_at >= cutoff_date).count()

        sources = [
            {"name": "Website", "value": int(total_leads * 0.45), "percentage": 45.0},
            {"name": "Instagram", "value": int(total_leads * 0.25), "percentage": 25.0},
            {"name": "Referral", "value": int(total_leads * 0.18), "percentage": 18.0},
            {"name": "Email", "value": int(total_leads * 0.12), "percentage": 12.0},
        ]

        calculated_total = sum(source["value"] for source in sources)
        if total_leads > 0 and calculated_total != total_leads:
            # Keep chart totals consistent with database totals.
            sources[0]["value"] += total_leads - calculated_total

        return LeadSourcesResponse(sources=sources, total=total_leads)
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error building lead sources payload")
        return LeadSourcesResponse(sources=[], total=0)


@router.get("/ai-activity", response_model=AIActivityResponse)
async def get_ai_activity(
    limit: int = Query(10, ge=1, le=200, description="Max activities to return"),
    demo_only: bool = Query(True, description="Return only demo-tagged data"),
    db: Session = Depends(get_db),
):
    """Return recent cross-entity activity from leads, appointments, and conversations.

    The feed includes records from the last 24 hours and is sorted newest-first.
    """
    activities: List[Dict] = []
    activity_id = 1
    yesterday = datetime.utcnow() - timedelta(hours=24)

    # Leads
    try:
        recent_leads = (
            apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only)
            .filter(models.Lead.created_at >= yesterday)
            .order_by(desc(models.Lead.created_at))
            .limit(limit)
            .all()
        )
        for lead in recent_leads:
            ts = getattr(lead, "created_at", None) or datetime.utcnow()
            activities.append(
                {
                    "id": activity_id,
                    "type": "lead_captured",
                    "title": "New lead captured",
                    "description": (
                        f"{lead.name or 'Anonymous'} - "
                        f"${lead.budget_max if lead.budget_max is not None else 'Any budget'}"
                    ),
                    "status": "completed",
                    "timestamp": ts,
                }
            )
            activity_id += 1

            if getattr(lead, "temperature", None) in ["hot", "warm"]:
                activities.append(
                    {
                        "id": activity_id,
                        "type": "lead_qualified",
                        "title": f"Lead qualified as {str(lead.temperature).upper()}",
                        "description": f"{lead.name or 'Lead'} - {lead.timeline or 'Timeline unknown'}",
                        "status": "completed",
                        "timestamp": ts,
                    }
                )
                activity_id += 1
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error building lead portion of AI activity feed")

    # Appointments
    try:
        recent_appointments = (
            db.query(models.Appointment)
            .filter(models.Appointment.scheduled_time >= yesterday)
            .join(models.Lead, models.Appointment.lead_id == models.Lead.id)
            .order_by(desc(models.Appointment.scheduled_time))
        )
        if should_filter_demo(demo_only):
            recent_appointments = apply_lead_demo_filter(recent_appointments, models.Lead, demo_only)
        recent_appointments = recent_appointments.limit(limit).all()

        for appt in recent_appointments:
            ts = getattr(appt, "scheduled_time", None) or datetime.utcnow()
            addr = getattr(appt, "property_address", None) or "Property"
            activities.append(
                {
                    "id": activity_id,
                    "type": "appointment_booked",
                    "title": "Showing booked",
                    "description": f"{addr} - {ts.strftime('%b %d, %I:%M %p')}",
                    "status": "completed" if getattr(appt, "status", None) == "scheduled" else "in_progress",
                    "timestamp": ts,
                }
            )
            activity_id += 1
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error building appointments portion of AI activity feed")

    # Conversations
    try:
        recent_conversations = (
            db.query(models.Conversation)
            .filter(models.Conversation.created_at >= yesterday)
            .join(models.Lead, models.Conversation.lead_id == models.Lead.id)
            .order_by(desc(models.Conversation.created_at))
        )
        if should_filter_demo(demo_only):
            recent_conversations = apply_lead_demo_filter(recent_conversations, models.Lead, demo_only)
        recent_conversations = recent_conversations.limit(5).all()

        for conv in recent_conversations:
            ts = getattr(conv, "created_at", None) or datetime.utcnow()
            session_id = (getattr(conv, "session_id", None) or "")[:8] or "unknown"
            activities.append(
                {
                    "id": activity_id,
                    "type": "conversation_started",
                    "title": "New conversation started",
                    "description": f"Session: {session_id}...",
                    "status": "completed",
                    "timestamp": ts,
                }
            )
            activity_id += 1
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error building conversations portion of AI activity feed")

    activities.sort(key=lambda item: item.get("timestamp") or datetime.min, reverse=True)
    return AIActivityResponse(activities=activities[:limit])


@router.get("/analytics/dashboard-stats", response_model=DashboardStats)
async def get_dashboard_stats(
    demo_only: bool = Query(True, description="Return only demo-tagged data"),
    db: Session = Depends(get_db),
):
    """Return key dashboard KPIs using the active request DB session."""
    try:
        lead_query = apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only)
        total_leads = lead_query.count()
        hot_leads = lead_query.filter(models.Lead.temperature == "hot").count()
        warm_leads = lead_query.filter(models.Lead.temperature == "warm").count()
        cold_leads = lead_query.filter(models.Lead.temperature == "cold").count()
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error computing lead dashboard stats; returning zeroed values")
        total_leads = 0
        hot_leads = 0
        warm_leads = 0
        cold_leads = 0

    new_leads_today = 0
    new_leads_week = 0
    total_appointments = 0
    upcoming_appointments = 0
    conversion_rate = 0.0

    try:
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        lead_query = apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only)
        new_leads_today = lead_query.filter(models.Lead.created_at >= today_start).count()

        week_start = datetime.utcnow() - timedelta(days=7)
        new_leads_week = lead_query.filter(models.Lead.created_at >= week_start).count()

        total_appointments_q = db.query(func.count(models.Appointment.id)).select_from(models.Appointment)
        if should_filter_demo(demo_only):
            total_appointments_q = total_appointments_q.join(
                models.Lead, models.Appointment.lead_id == models.Lead.id
            )
            total_appointments_q = apply_lead_demo_filter(total_appointments_q, models.Lead, demo_only)
        total_appointments = total_appointments_q.scalar() or 0

        upcoming_appointments_q = db.query(func.count(models.Appointment.id)).select_from(models.Appointment)
        if should_filter_demo(demo_only):
            upcoming_appointments_q = upcoming_appointments_q.join(
                models.Lead, models.Appointment.lead_id == models.Lead.id
            )
            upcoming_appointments_q = apply_lead_demo_filter(upcoming_appointments_q, models.Lead, demo_only)
        upcoming_appointments = (
            upcoming_appointments_q.filter(models.Appointment.scheduled_time > datetime.utcnow())
            .filter(models.Appointment.status == "scheduled")
            .scalar()
            or 0
        )

        leads_with_appointments_q = db.query(models.Appointment.lead_id).filter(
            models.Appointment.lead_id.isnot(None)
        )
        if should_filter_demo(demo_only):
            leads_with_appointments_q = leads_with_appointments_q.join(
                models.Lead, models.Appointment.lead_id == models.Lead.id
            )
            leads_with_appointments_q = apply_lead_demo_filter(leads_with_appointments_q, models.Lead, demo_only)
        leads_with_appointments = leads_with_appointments_q.distinct().count()
        conversion_rate = (leads_with_appointments / total_leads * 100) if total_leads > 0 else 0.0
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error computing non-lead dashboard stats")

    return DashboardStats(
        total_leads=total_leads,
        hot_leads=hot_leads,
        warm_leads=warm_leads,
        cold_leads=cold_leads,
        new_leads_today=new_leads_today,
        new_leads_week=new_leads_week,
        total_appointments=total_appointments,
        upcoming_appointments=upcoming_appointments,
        conversion_rate=round(conversion_rate, 1),
    )


@router.get("/analytics/leads-by-source")
def leads_by_source(db: Session = Depends(get_db)):
    """Legacy compatibility endpoint retained for existing dashboard widgets."""
    try:
        results = (
            apply_lead_demo_filter(_lead_query(db), models.Lead, True)
            .with_entities(models.Lead.source_channel, func.count(models.Lead.id).label("count"))
            .group_by(models.Lead.source_channel)
            .order_by(desc(func.count(models.Lead.id)))
            .all()
        )

        payload = []
        for source, count in results:
            source_name = source.value if hasattr(source, "value") else source
            payload.append({"source": source_name or "unknown", "count": int(count)})

        if not payload:
            payload = [
                {"source": "website", "count": 0},
                {"source": "instagram", "count": 0},
                {"source": "referral", "count": 0},
            ]

        return payload
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error computing leads-by-source analytics")
        return []


@router.get("/analytics/leads-trend")
def leads_trend(
    db: Session = Depends(get_db),
    days: int = Query(30, ge=1, le=365),
    demo_only: bool = Query(True, description="Return only demo-tagged data"),
):
    """Legacy compatibility endpoint that returns daily lead counts over time."""
    try:
        now = datetime.utcnow()
        start_date = now - timedelta(days=days - 1)

        trend = []
        for i in range(days):
            day = (start_date + timedelta(days=i)).date()
            day_start = datetime(day.year, day.month, day.day)
            day_end = day_start + timedelta(days=1)

            count = (
                apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only).with_entities(func.count(models.Lead.id))
                .filter(models.Lead.created_at >= day_start)
                .filter(models.Lead.created_at < day_end)
                .scalar()
                or 0
            )
            trend.append({"date": day.isoformat(), "count": int(count)})

        return trend
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error computing leads trend")
        return []


@router.get("/analytics/performance-metrics")
def performance_metrics(
    demo_only: bool = Query(True, description="Return only demo-tagged data"),
    db: Session = Depends(get_db),
):
    """Legacy compatibility endpoint for additional dashboard metrics."""
    try:
        total_deals_closed = (
            db.query(func.count(models.Appointment.id))
            .filter(models.Appointment.status == "completed")
        )
        if should_filter_demo(demo_only):
            total_deals_closed = total_deals_closed.join(models.Lead, models.Appointment.lead_id == models.Lead.id)
            total_deals_closed = apply_lead_demo_filter(total_deals_closed, models.Lead, demo_only)
        total_deals_closed = (
            total_deals_closed.scalar()
            or 0
        )

        total_appointments_q = db.query(func.count(models.Appointment.id))
        if should_filter_demo(demo_only):
            total_appointments_q = total_appointments_q.join(models.Lead, models.Appointment.lead_id == models.Lead.id)
            total_appointments_q = apply_lead_demo_filter(total_appointments_q, models.Lead, demo_only)
        total_appointments = total_appointments_q.scalar() or 0

        total_leads = (
            apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only)
            .with_entities(func.count(models.Lead.id))
            .scalar()
            or 0
        )
        avg_booking_rate = float(total_appointments) / float(total_leads) if total_leads > 0 else 0.0

        features_counter: Dict[str, int] = {}
        leads = apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only).filter(
            models.Lead.must_have_features.isnot(None)
        ).all()
        for lead in leads:
            parts = [
                part.strip().lower()
                for part in (lead.must_have_features or "").split(",")
                if part.strip()
            ]
            for part in parts:
                features_counter[part] = features_counter.get(part, 0) + 1

        neighborhood_counter: Dict[str, int] = {}
        leads = apply_lead_demo_filter(_lead_query(db), models.Lead, demo_only).filter(
            models.Lead.preferred_neighborhoods.isnot(None)
        ).all()
        for lead in leads:
            parts = [
                part.strip().lower()
                for part in (lead.preferred_neighborhoods or "").split(",")
                if part.strip()
            ]
            for part in parts:
                neighborhood_counter[part] = neighborhood_counter.get(part, 0) + 1

        most_requested_features = sorted(
            features_counter.items(), key=lambda item: item[1], reverse=True
        )[:10]
        most_popular_neighborhoods = sorted(
            neighborhood_counter.items(), key=lambda item: item[1], reverse=True
        )[:10]

        return {
            "total_deals_closed": int(total_deals_closed),
            "avg_appointment_booking_rate": round(avg_booking_rate, 4),
            "most_requested_features": [
                {"feature": feature, "count": count}
                for feature, count in most_requested_features
            ],
            "most_popular_neighborhoods": [
                {"neighborhood": neighborhood, "count": count}
                for neighborhood, count in most_popular_neighborhoods
            ],
        }
    except Exception:
        _rollback_if_needed(db)
        logger.exception("Error computing performance metrics")
        return {
            "total_deals_closed": 0,
            "avg_appointment_booking_rate": 0.0,
            "most_requested_features": [],
            "most_popular_neighborhoods": [],
        }
