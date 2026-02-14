from __future__ import annotations

import logging
from datetime import datetime, timedelta

from backend.database import models
from backend.database.connection import SessionLocal
from backend.services.follow_up_service import FollowUpService

LOGGER = logging.getLogger(__name__)


def process_follow_ups() -> None:
    db = SessionLocal()
    svc = FollowUpService(db=db, logger=LOGGER)
    try:
        due = svc.get_due_follow_ups()
        LOGGER.info("Follow-up scheduler: %d due follow-ups", len(due))
        for item in due:
            ok = svc.send_follow_up(item.id)
            LOGGER.info("Follow-up id=%s send result=%s", item.id, ok)

        # Stale leads (7+ days no contact): create no-response follow-up if none pending
        stale_cutoff = datetime.utcnow() - timedelta(days=7)
        stale_leads = (
            db.query(models.Lead)
            .filter(models.Lead.last_contact_at != None)
            .filter(models.Lead.last_contact_at <= stale_cutoff)
            .all()
        )
        for lead in stale_leads:
            pending = (
                db.query(models.FollowUp)
                .filter(models.FollowUp.lead_id == lead.id)
                .filter(models.FollowUp.status == models.FollowUpStatus.PENDING.value)
                .count()
            )
            if pending == 0:
                svc.create_follow_up(
                    lead.id, models.FollowUpType.NO_RESPONSE.value, 0
                )
                LOGGER.info("Created stale-lead follow-up for lead=%s", lead.id)
    finally:
        svc.close()
