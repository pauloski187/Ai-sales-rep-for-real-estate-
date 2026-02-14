from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from backend.agents.follow_up_templates import TEMPLATES
from backend.database import models
from backend.database.connection import SessionLocal
from backend.services.gmail_service import send_email, send_email_smtp
from backend.config import get_settings


class FollowUpService:
    def __init__(self, db: Optional[Session] = None, logger: Optional[logging.Logger] = None):
        self.db = db or SessionLocal()
        self._own_db = db is None
        self.logger = logger or logging.getLogger(__name__)

    def close(self) -> None:
        if self._own_db:
            self.db.close()

    def _log_ai_action(
        self,
        lead_id: Optional[int],
        action_type: str,
        description: str,
        status: str = "scheduled",
        scheduled_time: Optional[datetime] = None,
        completed_time: Optional[datetime] = None,
    ) -> None:
        try:
            self.db.add(
                models.AIAction(
                    lead_id=lead_id,
                    action_type=action_type,
                    description=description,
                    status=status,
                    scheduled_time=scheduled_time,
                    completed_time=completed_time,
                    created_at=datetime.utcnow(),
                )
            )
            self.db.commit()
        except Exception:
            self.db.rollback()
            self.logger.exception("Failed to log AI action type=%s lead_id=%s", action_type, lead_id)

    def _template_for_type(self, follow_up_type: str, days_delay: int) -> str:
        if follow_up_type == models.FollowUpType.NO_RESPONSE.value:
            return "no_response_24h" if days_delay <= 1 else "no_response_3days"
        if follow_up_type == models.FollowUpType.POST_VIEWING.value:
            return "post_viewing_same_day"
        if follow_up_type == models.FollowUpType.DECISION_PENDING.value:
            return "decision_pending_3days"
        if follow_up_type == models.FollowUpType.OBJECTION_HANDLING.value:
            return "price_objection"
        return "no_response_24h"

    def create_follow_up(self, lead_id: int, follow_up_type: str, days_delay: float) -> models.FollowUp:
        lead = self.db.query(models.Lead).filter(models.Lead.id == lead_id).first()
        if not lead:
            raise ValueError(f"Lead {lead_id} not found")

        scheduled_at = datetime.utcnow() + timedelta(days=days_delay)
        template_key = self._template_for_type(follow_up_type, int(days_delay))
        follow = models.FollowUp(
            lead_id=lead_id,
            stage=lead.current_stage or models.FollowUpStage.NEW_INQUIRY.value,
            follow_up_type=follow_up_type,
            scheduled_at=scheduled_at,
            status=models.FollowUpStatus.PENDING.value,
            message_template=template_key,
            metadata_json={"days_delay": days_delay},
        )
        self.db.add(follow)
        lead.next_follow_up_at = scheduled_at
        self.db.commit()
        self.db.refresh(follow)
        self._log_ai_action(
            lead_id=lead_id,
            action_type="follow_up_scheduled",
            description=f"Scheduled {follow_up_type} follow-up for {scheduled_at.isoformat()}",
            status="scheduled",
            scheduled_time=scheduled_at,
        )
        self.logger.info("Created follow-up id=%s lead=%s type=%s at=%s", follow.id, lead_id, follow_up_type, scheduled_at)
        return follow

    def get_due_follow_ups(self) -> List[models.FollowUp]:
        now = datetime.utcnow()
        return (
            self.db.query(models.FollowUp)
            .filter(models.FollowUp.status == models.FollowUpStatus.PENDING.value)
            .filter(models.FollowUp.scheduled_at <= now)
            .order_by(models.FollowUp.scheduled_at.asc())
            .all()
        )

    def _render_message(self, follow_up: models.FollowUp, lead: models.Lead) -> str:
        template = TEMPLATES.get(follow_up.message_template, TEMPLATES["no_response_24h"])
        try:
            if callable(template):
                return template(lead)
            return str(template)
        except Exception:
            return str(template)

    def send_follow_up(self, follow_up_id: int) -> bool:
        follow = self.db.query(models.FollowUp).filter(models.FollowUp.id == follow_up_id).first()
        if not follow:
            return False
        lead = self.db.query(models.Lead).filter(models.Lead.id == follow.lead_id).first()
        if not lead or not lead.email:
            follow.status = models.FollowUpStatus.FAILED.value
            follow.sent_at = datetime.utcnow()
            self.db.commit()
            return False

        body = self._render_message(follow, lead)
        subject = "Following up on your property inquiry"
        sent_ok = False
        try:
            sent_ok = send_email(lead.email, subject, body)
        except Exception:
            self.logger.exception("Follow-up Gmail API send failed for id=%s", follow_up_id)

        if not sent_ok:
            settings = get_settings()
            if settings.GMAIL_APP_PASSWORD:
                smtp_result = send_email_smtp(
                    smtp_host="smtp.gmail.com",
                    smtp_port=587,
                    username=settings.GMAIL_ADDRESS,
                    app_password=settings.GMAIL_APP_PASSWORD,
                    to=lead.email,
                    subject=subject,
                    body=body,
                )
                sent_ok = smtp_result.get("status") == "OK"

        follow.sent_at = datetime.utcnow()
        follow.status = models.FollowUpStatus.SENT.value if sent_ok else models.FollowUpStatus.FAILED.value
        lead.last_contact_at = datetime.utcnow()
        self.db.commit()
        self._log_ai_action(
            lead_id=follow.lead_id,
            action_type="follow_up_email",
            description=(
                f"Follow-up id={follow.id} sent to {lead.email}"
                if sent_ok
                else f"Follow-up id={follow.id} failed for {lead.email}"
            ),
            status="completed" if sent_ok else "failed",
            scheduled_time=follow.scheduled_at,
            completed_time=follow.sent_at,
        )
        return sent_ok

    def cancel_pending_follow_ups(self, lead_id: int) -> None:
        rows = (
            self.db.query(models.FollowUp)
            .filter(models.FollowUp.lead_id == lead_id)
            .filter(models.FollowUp.status == models.FollowUpStatus.PENDING.value)
            .all()
        )
        for item in rows:
            item.status = models.FollowUpStatus.CANCELLED.value
        self.db.commit()
        if rows:
            self._log_ai_action(
                lead_id=lead_id,
                action_type="follow_up_cancelled",
                description=f"Cancelled {len(rows)} pending follow-up(s)",
                status="completed",
                completed_time=datetime.utcnow(),
            )
        self.logger.info("Cancelled %d pending follow-ups for lead=%s", len(rows), lead_id)

    def update_lead_stage(self, lead_id: int, new_stage: str) -> None:
        lead = self.db.query(models.Lead).filter(models.Lead.id == lead_id).first()
        if not lead:
            return

        lead.current_stage = new_stage
        lead.stage_changed_at = datetime.utcnow()
        lead.last_contact_at = datetime.utcnow()
        self.cancel_pending_follow_ups(lead_id)

        # Trigger stage-specific follow-up scheduling
        if new_stage == models.FollowUpStage.NEW_INQUIRY.value:
            self.create_follow_up(lead_id, models.FollowUpType.NO_RESPONSE.value, 1)
        elif new_stage == models.FollowUpStage.VIEWING_SCHEDULED.value:
            self.create_follow_up(lead_id, models.FollowUpType.POST_VIEWING.value, 0.5)
        elif new_stage == models.FollowUpStage.VIEWED.value:
            self.create_follow_up(lead_id, models.FollowUpType.DECISION_PENDING.value, 3)
        elif new_stage == models.FollowUpStage.NEGOTIATION.value:
            self.create_follow_up(lead_id, models.FollowUpType.OBJECTION_HANDLING.value, 1)

        self.db.commit()
