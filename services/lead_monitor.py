from __future__ import annotations

def should_skip_email(from_email: str, subject: str) -> bool:
    """
    Check if email should be skipped (not processed at all).
    Returns True if email is spam/automated/not real estate.
    """
    from_lower = (from_email or "").lower()
    subject_lower = (subject or "").lower()

    # Banking/Financial - NEVER real estate inquiries
    BANK_PATTERNS = [
        "@ubagroup.com",
        "@gtbank.com",
        "@zenithbank.com",
        "@firstbank",
        "@accessbank",
        "@fidelitybank",
        "estatement@",
        "alert@",
        "notification@",
        "bankstatement",
        "transaction",
        "account statement",
    ]

    # Social Media - NEVER real estate inquiries
    SOCIAL_PATTERNS = [
        "@twitter.com",
        "info@twitter",
        "notify@twitter",
        "@facebook.com",
        "@linkedin.com",
        "@instagram.com",
        "notifications@",
        "updates@",
    ]

    # Automated/System - NEVER real estate inquiries
    AUTOMATED_PATTERNS = [
        "noreply@",
        "no-reply@",
        "donotreply@",
        "automated@",
        "system@",
        "mailer-daemon@",
    ]

    # Newsletters/Digests - NEVER real estate inquiries
    NEWSLETTER_PATTERNS = [
        "@quora.com",
        "digest@",
        "newsletter@",
        "@medium.com",
        "@substack.com",
    ]

    # Check all patterns
    ALL_PATTERNS = BANK_PATTERNS + SOCIAL_PATTERNS + AUTOMATED_PATTERNS + NEWSLETTER_PATTERNS

    for pattern in ALL_PATTERNS:
        if pattern in from_lower or pattern in subject_lower:
            return True  # Skip this email!

    return False  # Process this email

import os
import re
import base64
from backend.services.lead_service import LeadExtractor
from sqlalchemy.orm import Session
from backend.database.connection import SessionLocal
from backend.database import crud
from backend.database.models import SourceChannelEnum


def is_real_estate_related(subject: str, body: str) -> bool:
    """Check if email is about real estate."""
    keywords = [
        "property", "house", "home", "apartment", "condo", "flat",
        "viewing", "showing", "tour", "visit", "inspection",
        "buy", "purchase", "sell", "rent", "lease",
        "real estate", "realtor", "agent", "broker",
        "bedroom", "bathroom", "sqft", "square feet",
        "available", "interested", "schedule", "appointment",
        "mortgage", "financing", "pre-approved", "budget",
        "neighborhood", "area", "location", "district"
    ]
    text = f"{subject} {body}".lower()
    return any(keyword in text for keyword in keywords)

def is_spam_or_automated(sender_email: str, subject: str, body: str) -> bool:
    """Check if email is spam or automated."""
    # Check sender domain
    spam_domains = [
        "@noreply", "@no-reply", "@notifications", "@newsletter",
        "@marketing", "@automated", "@system", "@mailer-daemon"
    ]
    blocked_senders = [
        "hello@cal.com",
        "notifications@cal.com",
        "calendar-notification@google.com",
    ]
    sender_lower = sender_email.lower()
    if sender_lower in blocked_senders:
        return True
    if any(domain in sender_lower for domain in spam_domains):
        return True
    # Check content
    spam_keywords = [
        "unsubscribe", "newsletter", "mailing list",
        "automated", "notification", "no-reply", "noreply",
        "marketing", "promotional", "advertisement",
        "do not reply", "system message",
        "delivery status notification", "message blocked",
        "new event has been scheduled", "need to reschedule or cancel"
    ]
    text = f"{subject} {body}".lower()
    return any(keyword in text for keyword in spam_keywords)

"""lead_monitor
================

Poll Gmail for new (unread) messages and process new leads:
- Read message content
- Send a personalized follow-up reply
- Mark the message as processed by adding a label and removing UNREAD

This module uses `backend.services.gmail_service` to authenticate and send
emails. It will create a label named `REALTY_PROCESSED` if it does not exist.
"""

import time
import logging
from datetime import datetime
from typing import Optional
import json

try:
    from googleapiclient.errors import HttpError
except Exception:  # pragma: no cover
    # Allows importing this module in minimal environments (ex: local scripts/tests)
    # even if Google client libs aren't installed.
    HttpError = Exception  # type: ignore[assignment]

def _get_gmail_fns():
    """
    Import Gmail send/auth lazily so this module can be imported in minimal
    environments without optional email dependencies.
    """
    from backend.services import gmail_service  # local import by design

    return (
        gmail_service.authenticate_gmail,
        gmail_service.send_email,
        gmail_service.send_email_smtp,
    )
from backend.services.imap_service import ImapClient
from backend.services.calendar_service import CalendarService
from backend.services.property_matcher import PropertyMatcher
from backend.agents.property_qa import PropertyQAAgent
from backend.agents.lead_qualifier import LeadQualifier
from backend.services.follow_up_service import FollowUpService
from backend.database import models as db_models
from backend.utils.email_formatter import format_general_response
from backend.config import get_settings
import re
WHITELIST_PATTERNS = [
    r"property", r"house", r"apartment", r"viewing", r"buy", r"rent",
    r"real estate", r"schedule", r"available", r"interested", r"tour"
]

BLACKLIST_PATTERNS = [
    r"unsubscribe", r"newsletter", r"noreply", r"automated", r"no-reply",
    r"mailing list", r"marketing"
]

BLACKLIST_SENDER_DOMAINS = [
    "@noreply", "@notifications", "@marketing", "@newsletter"
]
def is_lead_email(subject: str, body: str, sender_email: str, logger=None) -> bool:
    """
    Return True if the email passes all filters and should be replied to.
    Log all filter decisions.
    """
    text = f"{subject}\n{body}".lower()
    sender_email_lc = (sender_email or "").lower()
    # Blacklist sender domains
    for dom in BLACKLIST_SENDER_DOMAINS:
        if dom in sender_email_lc:
            if logger:
                logger.info(f"Filter: sender {sender_email} matches blacklisted domain {dom}, skipping.")
            return False
    # Blacklist patterns
    for pat in BLACKLIST_PATTERNS:
        if re.search(pat, text):
            if logger:
                logger.info(f"Filter: message matches blacklist pattern '{pat}', skipping.")
            return False
    # Whitelist patterns
    for pat in WHITELIST_PATTERNS:
        if re.search(pat, text):
            if logger:
                logger.info(f"Filter: message matches whitelist pattern '{pat}', will reply.")
            return True
    if logger:
        logger.info("Filter: message did not match any whitelist pattern, skipping.")
    return False

LOGGER = logging.getLogger(__name__)
if not LOGGER.handlers:
    logging.basicConfig(level=logging.INFO)


PROCESSED_LABEL = "REALTY_PROCESSED"

CLASSIFICATION_PROMPT = """You are a STRICT real estate inquiry classifier.
ONLY classify as real estate (true) if the email EXPLICITLY:
1. Asks about buying, renting, or selling a house/apartment/land
2. Mentions specific property requirements (bedrooms, location, budget)
3. Is clearly from a potential buyer/renter/tenant

CLASSIFY AS NOT REAL ESTATE (false) if email is:
- Bank statements or financial alerts
- Social media notifications
- Newsletters or digests
- System/automated messages
- Marketing/promotional content
- Anything OTHER than someone genuinely interested in property

Email to classify:
From: {from_email}
Subject: {subject}
Body: {body}

Return ONLY: {{"is_real_estate": true/false, "reason": "brief explanation"}}"""


def classify_with_ai(from_email: str, subject: str, body: str) -> tuple[bool, str]:
    """
    Strictly classify whether an email is a real estate inquiry.
    Safety default: if classification fails, return (False, <reason>) so we do not reply incorrectly.
    """
    try:
        from langchain_groq import ChatGroq

        settings = get_settings()
        llm = ChatGroq(
            api_key=getattr(settings, "groq_api_key", None) or getattr(settings, "GROQ_API_KEY", None),
            model_name="llama-3.3-70b-versatile",
            temperature=0,
        )
        prompt = CLASSIFICATION_PROMPT.format(
            from_email=from_email or "",
            subject=subject or "",
            body=(body or "")[:8000],
        )
        resp = llm.invoke(prompt)
        content = (getattr(resp, "content", "") or "").strip()

        # Handle code fences / extra text defensively.
        if "```" in content:
            content = content.replace("```json", "").replace("```", "").strip()
        if not content.startswith("{"):
            m = re.search(r"\{.*\}", content, re.DOTALL)
            if m:
                content = m.group(0)

        data = json.loads(content)
        is_re = bool(data.get("is_real_estate", False))
        reason = str(data.get("reason", "") or "").strip()
        return is_re, reason or ("classified as real estate" if is_re else "classified as not real estate")
    except Exception as e:
        LOGGER.error("AI classification failed; defaulting to NOT REAL ESTATE. err=%s", e)
        return False, f"AI classification failed: {e}"


def _log_email_decision(
    *,
    from_email: str,
    subject: str,
    skipped: bool,
    is_real_estate: bool,
    reason: str,
) -> None:
    action = "CREATING LEAD & REPLYING" if is_real_estate else "IGNORING"
    LOGGER.info(
        f"""
╔══════════════════════════════════════════════════════
║ EMAIL DECISION:
║ From: {from_email}
║ Subject: {subject}
║
║ Domain Check: {'SKIPPED (spam domain)' if skipped else 'PASSED'}
║ AI Classification: {'REAL ESTATE' if is_real_estate else 'NOT REAL ESTATE'}
║ Reason: {reason}
║ Action: {action}
╚══════════════════════════════════════════════════════
""".rstrip()
    )


def _send_reply(sender_email: str, subject: str, reply_text: str) -> bool:
    # Uses Resend via backend.services.gmail_service.send_email()
    _, send_email, _ = _get_gmail_fns()
    return send_email(sender_email, subject, reply_text)


def _process_parsed_email(
    *,
    msg_ref: str,
    sender_name: str,
    sender_email: str,
    subject: str,
    body: str,
    mark_processed_cb,
    preclassification: Optional[tuple[bool, str]] = None,
) -> None:
    """Core processing that doesn't depend on Gmail API message objects."""
    try:
        settings = get_settings()

        # Ensure we don't reply to ourselves
        our_address = getattr(settings, "GMAIL_ADDRESS", "")
        if sender_email and our_address and sender_email.lower() == our_address.lower():
            LOGGER.info("Skipping %s: from self", msg_ref)
            mark_processed_cb()
            return

        # Hard-block: never process or reply to skip-list senders/subjects.
        if should_skip_email(sender_email, subject):
            LOGGER.info("Skipping %s: skip list matched (%s | %s)", msg_ref, sender_email, subject)
            _log_email_decision(
                from_email=sender_email,
                subject=subject,
                skipped=True,
                is_real_estate=False,
                reason="skip list matched",
            )
            mark_processed_cb()
            return

        # Strict AI classification BEFORE any AI extraction / lead creation.
        if preclassification is None:
            LOGGER.info("📧 CHECKING with AI: %s | %s", sender_email, subject)
            is_real_estate, reason = classify_with_ai(sender_email, subject, body)
        else:
            is_real_estate, reason = preclassification
        _log_email_decision(
            from_email=sender_email,
            subject=subject,
            skipped=False,
            is_real_estate=is_real_estate,
            reason=reason,
        )
        if not is_real_estate:
            mark_processed_cb()
            return

        # Fallback AI payload so downstream logic is safe even if extraction fails.
        ai_info: dict = {
            "name": sender_name or "Unknown",
            "email": sender_email,
            "phone": None,
            "budget": None,
            "budget_min": None,
            "budget_max": None,
            "timeline": None,
            "location": None,
            "location_preference": None,
            "property_type": None,
            "bedrooms": None,
            "urgency": "warm",
            "notes": f"Subject: {subject}",
        }

        # --- Save lead to DB ---
        qualifying_questions_text = ""
        missing_info_keys: list[str] = []
        qualification_status = "unqualified"
        suggestion_section = ""
        lead_id: Optional[int] = None
        db: Session = SessionLocal()
        try:
            ai_info = extract_lead_info_with_ai(sender_email, sender_name, subject, body)
            lead_qualifier = LeadQualifier()
            qualification_input = {
                "subject": subject,
                "body": body,
                "notes": ai_info.get("notes"),
                "classification_notes": ai_info.get("notes"),
                "budget": ai_info.get("budget"),
                "budget_min": ai_info.get("budget_min"),
                "budget_max": ai_info.get("budget_max"),
                "timeline": ai_info.get("timeline"),
                "phone": ai_info.get("phone"),
                "location_preference": ai_info.get("location_preference") or ai_info.get("location"),
                "property_type": ai_info.get("property_type"),
            }
            qualification_score = lead_qualifier.calculate_lead_score(qualification_input)
            temperature = lead_qualifier.classify_temperature(qualification_score)
            qualification_status = lead_qualifier.get_qualification_status(qualification_input)
            missing_info_keys = lead_qualifier.identify_missing_info(qualification_input)
            should_ask = lead_qualifier.should_ask_questions(qualification_score, qualification_status)
            if should_ask and missing_info_keys:
                qualifying_questions_text = lead_qualifier.generate_qualifying_questions(missing_info_keys)
            else:
                qualifying_questions_text = ""

            matcher = PropertyMatcher()
            objection = matcher.detect_objection(body)
            lead_stage = db_models.FollowUpStage.NEW_INQUIRY.value
            if objection:
                alternatives = matcher.find_alternatives(
                    lead_budget=ai_info.get("budget_min") or ai_info.get("budget_max") or ai_info.get("budget"),
                    current_location=ai_info.get("location_preference") or ai_info.get("location"),
                    objection_type=objection["type"],
                    bedrooms=ai_info.get("bedrooms"),
                )
                if alternatives:
                    suggestion_text = matcher.generate_suggestion_email(
                        lead_name=sender_name or ai_info.get("name") or "there",
                        objection=objection,
                        alternatives=alternatives,
                    )
                    suggestion_section = _strip_opening_greeting(suggestion_text) + "\n\n"
                    lead_stage = db_models.FollowUpStage.NEGOTIATION.value

            lead_data = {
                "name": sender_name,
                "email": sender_email,
                "notes": f"Subject: {subject}\nBody: {body}",
                "source_channel": SourceChannelEnum.GMAIL,
                "source_identifier": sender_email,
                "is_real_estate_related": 1,
                "classification_notes": ai_info.get("notes"),
                "timeline": ai_info.get("timeline"),
                "status": temperature,
                "temperature": temperature,
                "qualification_score": qualification_score,
                "qualification_status": qualification_status,
                "missing_info": missing_info_keys,
                "current_stage": lead_stage,
                "stage_changed_at": datetime.utcnow(),
                "last_contact_at": datetime.utcnow(),
            }
            if ai_info.get("budget_min") is not None:
                lead_data["budget_min"] = ai_info["budget_min"]
            if ai_info.get("budget_max") is not None:
                lead_data["budget_max"] = ai_info["budget_max"]
            if ai_info.get("location"):
                lead_data["preferred_neighborhoods"] = ai_info["location"]
            lead_data["is_real_estate_related"] = True if lead_data.get("is_real_estate_related") else False
            lead = crud.create_lead(db, **lead_data)
            lead_id = lead.id
            # Save inbound email into unified conversation log.
            try:
                crud.create_conversation_message(
                    db,
                    lead_id=lead_id,
                    type="email_inbound",
                    channel="gmail",
                    direction="inbound",
                    sender="lead",
                    subject=subject or None,
                    content=body or "",
                    metadata={"msg_ref": msg_ref},
                )
            except Exception:
                LOGGER.exception("Failed to save inbound email conversation for lead_id=%s msg_ref=%s", lead_id, msg_ref)
        except Exception as e:
            LOGGER.error("Failed to save lead to DB: %s", e)
        finally:
            db.close()

        # Q&A section
        qa_section = ""
        qa_agent = PropertyQAAgent(logger=LOGGER)
        if qa_agent.has_question(body):
            qa_lead_info = {
                "name": sender_name or ai_info.get("name"),
                "email": sender_email,
                "location_preference": ai_info.get("location_preference") or ai_info.get("location"),
                "property_type": ai_info.get("property_type"),
                "timeline": ai_info.get("timeline"),
                "budget": ai_info.get("budget"),
                "phone": ai_info.get("phone"),
            }
            questions = _extract_questions(body)
            if not questions:
                questions = [body.strip().splitlines()[0][:160] + "?"]
            qa_lines: list[str] = []
            for question in questions:
                question_type = qa_agent.detect_question_type(question)
                if question_type == "viewing":
                    continue
                qa_answer = qa_agent.answer_question(question_type, question, qa_lead_info)
                qa_lines.append(f"Q: {question}\nA: {qa_answer}")
            if qa_lines:
                qa_section = (
                    "Thanks for your inquiry. Let me answer your questions:\n\n"
                    + "\n\n".join(qa_lines)
                    + "\n\n"
                )

        qualification_section = ""
        if qualifying_questions_text and qualification_status != "fully_qualified":
            qualification_section = f"{qualifying_questions_text}\n\n"

        # Booking section stays the same as existing flow
        booking_section = ""
        booking_confirmed = False
        booking_property_address = (
            ai_info.get("location_preference")
            or ai_info.get("location")
            or "Property address to be confirmed"
        )
        if _has_booking_intent(subject, body):
            requested_dt = _extract_requested_datetime(subject, body, ai_info)
            if requested_dt:
                calendar = CalendarService()
                is_available = calendar.check_availability(requested_dt, duration_minutes=30)
                if is_available:
                    booking_result = calendar.create_booking(
                        name=sender_name or ai_info.get("name") or "Client",
                        email=sender_email,
                        start_time=requested_dt,
                        property_address=booking_property_address,
                        phone=ai_info.get("phone"),
                        notes="Auto-booked from lead monitor",
                    )
                    if booking_result.get("success"):
                        booking_uid = booking_result.get("booking_uid", "")
                        booking_link = (
                            f"https://cal.com/bookings/{booking_uid}"
                            if booking_uid
                            else "Booking link unavailable"
                        )
                        booking_section = (
                            "Great news! I've scheduled your property viewing.\n\n"
                            f"📍 Property Address: {booking_property_address}\n"
                            f"📅 Date: {requested_dt.strftime('%A, %B %d, %Y')}\n"
                            f"⏰ Time: {requested_dt.strftime('%I:%M %p')}\n"
                            f"🔗 Booking Confirmation: {booking_link}\n\n"
                            "Please confirm this works for you. "
                            "If you need any changes, just reply and I will update it.\n\n"
                        )
                        booking_confirmed = True
                        _log_ai_action(
                            lead_id=lead_id,
                            action_type="appointment_booked",
                            description=(
                                f"Auto-booked viewing for {requested_dt.isoformat()} at {booking_property_address}"
                            ),
                            status="completed",
                            scheduled_time=requested_dt,
                            completed_time=datetime.utcnow(),
                        )
                    else:
                        booking_section = (
                            "I checked availability but couldn't finalize the booking right now. "
                            "Please reply to confirm your preferred time and we'll lock it in manually.\n\n"
                        )
                else:
                    alternatives = calendar.get_available_slots(requested_dt.date(), count=3)
                    if alternatives:
                        alt_lines = "\n".join(
                            (
                                f"- {slot.strftime('%A, %B %d at %I:%M %p UTC')} | "
                                f"{_build_slot_booking_link(slot, calendar.event_type_id)}"
                            )
                            for slot in alternatives[:3]
                        )
                        booking_section = (
                            "Thank you for your preferred viewing time. "
                            f"Unfortunately, {requested_dt.strftime('%A, %B %d at %I:%M %p')} is unavailable.\n\n"
                            "Here are 3 alternative slots you can book directly:\n"
                            f"{alt_lines}\n\n"
                            "Please reply with your preferred option and I will confirm immediately.\n\n"
                        )
                    else:
                        booking_section = (
                            "That requested time is currently unavailable. "
                            "Please share another preferred date/time and I will check again.\n\n"
                        )
            else:
                booking_section = (
                    "I can schedule this for you, but I need an exact date and time "
                    "(example: 'tomorrow at 2 PM').\n\n"
                )

        message = (
            f"Thanks for reaching out to RealtyFlow AI. I received your message regarding '{subject}'.\n\n"
            f"{qa_section}"
            f"{qualification_section}"
            f"{suggestion_section}"
            f"{booking_section}"
            "For reference, here is a summary of your request:\n"
            f"{(body or '')[:1000]}\n\n"
            "Please let me know if you have any questions."
        )
        reply_text = format_general_response(
            lead_name=sender_name or "there",
            message=message,
        )

        # Follow-up and stage tracking workflow (unchanged)
        if lead_id is not None:
            follow_db = SessionLocal()
            follow_service = FollowUpService(db=follow_db, logger=LOGGER)
            try:
                follow_service.cancel_pending_follow_ups(lead_id)
                new_stage = _infer_stage_from_email(subject, body, booking_confirmed)
                follow_service.update_lead_stage(lead_id, new_stage)
            except Exception:
                LOGGER.exception("Follow-up stage/schedule update failed for lead_id=%s", lead_id)
            finally:
                follow_service.close()

        dry_run = bool(getattr(settings, "GMAIL_DRY_RUN", False)) or bool(
            os.environ.get("GMAIL_DRY_RUN", "").lower() in ["1", "true", "yes"]
        )
        if dry_run:
            LOGGER.info("[DRY RUN] Would reply to %s (%s) subject='Re: %s'", sender_email, msg_ref, subject)
        else:
            sent_ok = _send_reply(sender_email, f"Re: {subject}", reply_text)
            if not sent_ok:
                LOGGER.error("Failed to send Resend reply for %s to %s", msg_ref, sender_email)
                _log_ai_action(
                    lead_id=lead_id,
                    action_type="email_reply",
                    description=f"Failed to send reply email for {msg_ref}",
                    status="failed",
                    completed_time=datetime.utcnow(),
                )
                return
            _log_ai_action(
                lead_id=lead_id,
                action_type="email_reply",
                description=f"Sent reply email for {msg_ref}",
                status="completed",
                completed_time=datetime.utcnow(),
            )

        # Save outbound reply (or intended reply in dry-run) into unified conversation log.
        if lead_id is not None:
            conv_db: Session = SessionLocal()
            try:
                crud.create_conversation_message(
                    conv_db,
                    lead_id=lead_id,
                    type="email_outbound",
                    channel="gmail",
                    direction="outbound",
                    sender="ai",
                    subject=(f"Re: {subject}" if subject else None),
                    content=reply_text,
                    metadata={"in_reply_to": msg_ref, "dry_run": bool(dry_run)},
                )
            except Exception:
                LOGGER.exception("Failed to save outbound email conversation for lead_id=%s msg_ref=%s", lead_id, msg_ref)
            finally:
                conv_db.close()

        mark_processed_cb()
        LOGGER.info("Processed %s from %s", msg_ref, sender_email)
    except Exception:
        LOGGER.exception("Unexpected error processing %s", msg_ref)


def poll_once_imap(max_results: int = 10) -> None:
    """Poll Gmail via IMAP for unseen messages and auto-reply via SMTP."""
    from datetime import timedelta
    from email.utils import parsedate_to_datetime

    settings = get_settings()
    username = getattr(settings, "GMAIL_ADDRESS", "") or ""
    app_pw = getattr(settings, "GMAIL_APP_PASSWORD", "") or ""
    if not (username and app_pw):
        LOGGER.error("IMAP polling requires GMAIL_ADDRESS and GMAIL_APP_PASSWORD")
        return

    host = getattr(settings, "GMAIL_IMAP_HOST", "imap.gmail.com")
    port = int(getattr(settings, "GMAIL_IMAP_PORT", 993))
    mailbox = "INBOX"  # Always process INBOX, not All Mail, to match expectations.

    # Only check emails from last 30 days (prevents ancient unread notifications).
    days = int(os.environ.get("GMAIL_IMAP_SINCE_DAYS", "30") or "30")
    date_since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")

    # Optional Gmail raw query override; enforce date filter even if provided.
    gmail_query = (os.environ.get("GMAIL_IMAP_QUERY") or "").strip() or None
    if gmail_query:
        lowered = gmail_query.lower()
        if "newer_than:" not in lowered and "after:" not in lowered:
            gmail_query = f"{gmail_query} newer_than:{days}d"

    LOGGER.info("📂 Selected mailbox: %s", mailbox)
    LOGGER.info("🔍 IMAP Search: Inbox unread since %s", date_since)
    LOGGER.info("IMAP user=%s mailbox=%s query=%s", username, mailbox, gmail_query or "(UNSEEN SINCE)")

    with ImapClient(host=host, port=port, username=username, app_password=app_pw) as imapc:
        try:
            status, select_data = imapc.imap.select(mailbox)
            LOGGER.info("📊 Mailbox status: %s", select_data)
        except Exception:
            LOGGER.exception("Failed selecting mailbox %s", mailbox)

        uids = imapc.list_unseen(
            mailbox=mailbox,
            limit=max_results,
            gmail_query=gmail_query,
            since_date=date_since,
        )
        if not uids:
            LOGGER.info("No unseen IMAP messages found")
            return

        # Reverse list so newest emails are processed first.
        uids = list(reversed(uids))
        LOGGER.info("📊 Found %d recent unread emails", len(uids))
        LOGGER.info("📧 Processing %d emails (newest first)", len(uids))

        for uid in uids:
            try:
                msg = imapc.fetch_message(uid)
                sender_name = msg.get("sender_name") or ""
                sender_email = msg.get("sender_email") or ""
                subject = msg.get("subject") or ""
                email_date_str = msg.get("date") or ""
                body = msg.get("body") or ""

                # Validate age (skip if older than N days).
                email_date = None
                recent = True
                try:
                    email_date = parsedate_to_datetime(email_date_str) if email_date_str else None
                    if email_date:
                        cutoff = datetime.now(email_date.tzinfo) - timedelta(days=days)
                        if email_date < cutoff:
                            recent = False
                except Exception:
                    # If date parsing fails, process anyway (but skip-list still applies).
                    email_date = None
                    recent = True

                LOGGER.info(
                    f"""
╔════════════════════════════════════════════════════════
║ IMAP MESSAGE DEBUG:
║ Subject: {subject}
║ From: {sender_email}
║ Date: {email_date_str}
║ Age: {(datetime.now(email_date.tzinfo) - email_date).days if email_date else 'unknown'} days old
║ Processing: {'YES' if recent else 'NO (too old)'}
╚════════════════════════════════════════════════════════
""".rstrip()
                )

                if not recent:
                    LOGGER.info("⏭️  SKIPPED (too old): %s | %s", email_date_str, subject)
                    imapc.mark_processed(uid, label=PROCESSED_LABEL)
                    continue

                # Filtering logic (match Gmail API flow)
                if should_skip_email(sender_email, subject):
                    LOGGER.info("⏭️  SKIPPED (automated/spam): %s | %s", sender_email, subject)
                    LOGGER.info("Filtered (skip list): %s | %s", sender_email, subject)
                    _log_email_decision(
                        from_email=sender_email,
                        subject=subject,
                        skipped=True,
                        is_real_estate=False,
                        reason="skip list matched",
                    )
                    imapc.mark_processed(uid, label=PROCESSED_LABEL)
                    continue
                if is_spam_or_automated(sender_email, subject, body):
                    LOGGER.info("⏭️  SKIPPED (automated/spam): %s | %s", sender_email, subject)
                    LOGGER.info("Filtered (spam): %s | %s", sender_email, subject)
                    _log_email_decision(
                        from_email=sender_email,
                        subject=subject,
                        skipped=False,
                        is_real_estate=False,
                        reason="spam/automated filter matched",
                    )
                    imapc.mark_processed(uid, label=PROCESSED_LABEL)
                    continue

                LOGGER.info("📧 CHECKING with AI: %s | %s", sender_email, subject)
                is_real_estate, reason = classify_with_ai(sender_email, subject, body)
                _log_email_decision(
                    from_email=sender_email,
                    subject=subject,
                    skipped=False,
                    is_real_estate=is_real_estate,
                    reason=reason,
                )
                if not is_real_estate:
                    imapc.mark_processed(uid, label=PROCESSED_LABEL)
                    continue

                def _mark() -> None:
                    imapc.mark_processed(uid, label=PROCESSED_LABEL)

                _process_parsed_email(
                    msg_ref=f"imap:{uid}",
                    sender_name=sender_name,
                    sender_email=sender_email,
                    subject=subject,
                    body=body,
                    mark_processed_cb=_mark,
                    preclassification=(is_real_estate, reason),
                )
            except Exception:
                LOGGER.exception("Failed processing IMAP uid=%s", uid)


def _log_ai_action(
    lead_id: Optional[int],
    action_type: str,
    description: str,
    status: str = "scheduled",
    scheduled_time: Optional[datetime] = None,
    completed_time: Optional[datetime] = None,
) -> None:
    """Persist an AI activity event without failing lead processing flow."""
    db: Session = SessionLocal()
    try:
        db.add(
            db_models.AIAction(
                lead_id=lead_id,
                action_type=action_type,
                description=description,
                status=status,
                scheduled_time=scheduled_time,
                completed_time=completed_time,
                created_at=datetime.utcnow(),
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        LOGGER.exception("Failed to log AI action type=%s lead_id=%s", action_type, lead_id)
    finally:
        db.close()


def _decode_base64_urlsafe(data: str) -> str:
    """Decode Gmail URL-safe base64 body data into text."""
    if not data:
        return ""
    try:
        padding = "=" * (-len(data) % 4)
        return base64.urlsafe_b64decode(data + padding).decode("utf-8", errors="replace")
    except Exception:
        return ""


def _strip_html(html: str) -> str:
    """Convert simple HTML content into readable plain text."""
    if not html:
        return ""
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def extract_email_body(payload: dict) -> str:
    """Extract best available message body text from a Gmail payload."""
    plain_chunks: list[str] = []
    html_chunks: list[str] = []

    def walk(part: dict) -> None:
        mime = (part or {}).get("mimeType", "")
        body_data = ((part or {}).get("body", {}) or {}).get("data")
        if body_data:
            decoded = _decode_base64_urlsafe(body_data)
            if decoded:
                if mime == "text/plain":
                    plain_chunks.append(decoded)
                elif mime == "text/html":
                    html_chunks.append(decoded)
                elif not mime and not plain_chunks:
                    plain_chunks.append(decoded)

        for child in (part or {}).get("parts", []) or []:
            walk(child)

    walk(payload or {})

    if plain_chunks:
        return "\n\n".join(chunk.strip() for chunk in plain_chunks if chunk.strip()).strip()
    if html_chunks:
        html_text = "\n\n".join(chunk for chunk in html_chunks if chunk)
        return _strip_html(html_text)
    return ""


BOOKING_INTENT_PATTERNS = [
    r"\b(book|schedule|scheduling|set up|arrange)\b.{0,40}\b(viewing|showing|tour|visit|appointment|meeting)\b",
    r"\b(can we|could we|i want to|i'd like to)\b.{0,40}\b(view|see|tour|visit)\b",
    r"\bavailable\b.{0,20}\b(at|on)\b",
    r"\bviewing request\b",
]


def _has_booking_intent(subject: str, body: str) -> bool:
    text = f"{subject}\n{body}".lower()
    return any(re.search(pat, text, re.IGNORECASE | re.DOTALL) for pat in BOOKING_INTENT_PATTERNS)


def _extract_requested_datetime(subject: str, body: str, ai_info: dict) -> Optional[datetime]:
    """Best-effort extraction of requested viewing date/time from email + AI timeline."""
    text = f"{subject}\n{body}"
    # Common phrases: "tomorrow at 2 PM", "next Monday at 10:30am", "Feb 14 at 14:00"
    dt_match = re.search(
        r"\b("
        r"today|tomorrow|next\s+\w+|this\s+\w+|"
        r"[A-Za-z]+\s+\d{1,2}(?:,\s*\d{4})?|"
        r"\d{1,2}/\d{1,2}(?:/\d{2,4})?"
        r")\b\s*(?:at|by|around)?\s*"
        r"(\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\b",
        text,
        re.IGNORECASE,
    )
    calendar = CalendarService()
    if dt_match:
        date_str = dt_match.group(1).strip()
        time_str = dt_match.group(2).strip()
        parsed = calendar.parse_datetime(date_str, time_str)
        if parsed:
            return parsed

    timeline = (ai_info or {}).get("timeline")
    if isinstance(timeline, str):
        timeline_match = re.search(
            r"\b(today|tomorrow|next\s+\w+|this\s+\w+|[A-Za-z]+\s+\d{1,2}(?:,\s*\d{4})?)\b",
            timeline,
            re.IGNORECASE,
        )
        time_match = re.search(
            r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm)|\d{1,2}:\d{2})\b",
            text,
            re.IGNORECASE,
        )
        if timeline_match and time_match:
            parsed = calendar.parse_datetime(timeline_match.group(1), time_match.group(1))
            if parsed:
                return parsed

    return None


def _build_slot_booking_link(slot: datetime, event_type_id: int) -> str:
    return (
        "https://cal.com/bookings/new"
        f"?eventTypeId={event_type_id}&start={slot.astimezone().isoformat()}"
    )


def _build_agent_signature(settings) -> str:
    return (
        f"{settings.AGENT_NAME}\n"
        "Real Estate Agent\n"
        f"{settings.AGENT_COMPANY}\n"
        f"📧 {settings.AGENT_EMAIL}\n"
        f"📱 {settings.AGENT_PHONE or 'Not provided'}"
    )


def _extract_questions(body: str) -> list[str]:
    parts = re.split(r"\?\s*", body or "")
    questions: list[str] = []
    for part in parts:
        cleaned = (part or "").strip()
        if not cleaned:
            continue
        if len(cleaned) < 6:
            continue
        if re.search(r"\b(is|are|what|how|can|do|does|where|when|which|price|available|features?)\b", cleaned, re.IGNORECASE):
            questions.append(f"{cleaned}?")
    return questions


def _strip_opening_greeting(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    cleaned = re.sub(r"^Hi\s+[^,\n]+,\s*", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


def _infer_stage_from_email(subject: str, body: str, booking_confirmed: bool) -> str:
    text = f"{subject}\n{body}".lower()
    if any(tok in text for tok in ["too expensive", "price is high", "can't afford"]):
        return db_models.FollowUpStage.NEGOTIATION.value
    if any(tok in text for tok in ["need time to think", "let me think", "will decide later"]):
        return db_models.FollowUpStage.VIEWED.value
    if booking_confirmed:
        return db_models.FollowUpStage.VIEWING_SCHEDULED.value
    return db_models.FollowUpStage.NEW_INQUIRY.value


def ensure_label(service, label_name: str) -> Optional[str]:
    """Ensure a label with `label_name` exists and return its ID."""
    try:
        resp = service.users().labels().list(userId="me").execute()
        for lbl in resp.get("labels", []) or []:
            if lbl.get("name") == label_name:
                return lbl.get("id")

        body = {
            "name": label_name,
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show",
        }
        lbl = service.users().labels().create(userId="me", body=body).execute()
        return lbl.get("id")
    except HttpError as he:
        LOGGER.exception("Failed to ensure label %s: %s", label_name, he)
        return None
    except Exception:
        LOGGER.exception("Unexpected error ensuring label %s", label_name)
        return None


def extract_lead_info_with_ai(sender_email: str, sender_name: str, subject: str, body: str) -> dict:
    """Extract structured lead information using AI."""
    from langchain_groq import ChatGroq
    from backend.config import get_settings

    settings = get_settings()
    llm = ChatGroq(
        api_key=settings.groq_api_key,  # Fixed case-sensitivity issue
        model_name="llama-3.3-70b-versatile",  # Updated to the new recommended model
        temperature=0
    )

    extraction_prompt = f"""Extract lead information from this email:

From: {sender_name} <{sender_email}>
Subject: {subject}
Body: {body}

Extract and return ONLY a JSON object with these fields:
{{
  "name": "lead's full name (or sender_name if not in email)",
  "email": "{sender_email}",
  "phone": "phone number if mentioned, else null",
  "budget": "budget amount if mentioned, else null",
  "timeline": "when they want to buy/rent (e.g., 'this weekend', '3 months', 'ASAP'), else null",
  "location_preference": "desired location/neighborhood if mentioned, else null",
  "property_type": "type of property (apartment, house, condo, etc.) if mentioned, else null",
  "bedrooms": "number of bedrooms if mentioned, else null",
  "urgency": "hot (ready now), warm (1-3 months), or cold (exploring)",
  "notes": "any other relevant details"
}}

Return ONLY valid JSON, no markdown, no explanation."""

    response = None
    try:
        response = llm.invoke(extraction_prompt)
        import json
        
        # Get the raw content
        content = response.content.strip()
        
        # Log the raw response for debugging
        LOGGER.info(f"AI raw response: {content[:200]}")
        
        # Try to extract JSON from various formats
        if "```json" in content:
            # Extract content between ```json and ```
            json_match = re.search(r'```json\s*(\{.*?\})\s*```', content, re.DOTALL)
            if json_match:
                content = json_match.group(1)
        elif "```" in content:
            # Remove any backticks
            content = content.replace("```", "").strip()
        
        # Try to find JSON object in the response
        if not content.startswith("{"):
            # Try to find a JSON object anywhere in the response
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                content = json_match.group(0)
            else:
                raise ValueError("No JSON object found in AI response")
        
        lead_data = json.loads(content)
        lead_data["email"] = sender_email
        lead_data["name"] = lead_data.get("name") or sender_name or "Unknown"
        
        return lead_data
        
    except Exception as e:
        raw_content = getattr(response, "content", "N/A")
        LOGGER.error(f"AI extraction failed: {e}. Raw response: {str(raw_content)[:500]}")
        # Return minimal data on error
        return {
            "name": sender_name or "Unknown",
            "email": sender_email,
            "phone": None,
            "budget": None,
            "timeline": None,
            "location_preference": None,
            "property_type": None,
            "bedrooms": None,
            "urgency": "warm",
            "notes": f"Subject: {subject}"
        }


def process_message(
    service,
    msg_id: str,
    label_id: Optional[str],
    preclassification: Optional[tuple[bool, str]] = None,
) -> None:
    """Process a single Gmail message by replying and labeling it."""
    try:
        msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
        labels = msg.get("labelIds", []) or []

        # Skip if already processed
        if label_id and label_id in labels:
            LOGGER.info("Skipping message %s: already labeled", msg_id)
            return

        payload = msg.get("payload", {})
        headers = {h.get("name"): h.get("value") for h in payload.get("headers", [])}
        from_header = headers.get("From", "")
        subject = headers.get("Subject", "")

        # Parse sender email/name
        sender_name = ""
        sender_email = from_header
        if "<" in from_header and ">" in from_header:
            try:
                name_part, email_part = from_header.rsplit("<", 1)
                sender_name = name_part.strip().strip('"')
                sender_email = email_part.strip().strip("> ")
            except Exception:
                sender_email = from_header

        # --- Extract body text ---
        body = extract_email_body(payload)
        body_length = len(body or "")
        body_preview = (body or "").replace("\n", " ").strip()[:120]
        LOGGER.info("📧 Email body length: %d characters", body_length)
        LOGGER.info("📧 Body preview: %s", body_preview or "(empty)")

        # Ensure we don't reply to ourselves
        settings = get_settings()
        our_address = settings.GMAIL_ADDRESS
        if sender_email and our_address and sender_email.lower() == our_address.lower():
            LOGGER.info("Skipping message %s: from self", msg_id)
            return

        # Redundant hard-block: never process or reply to skip-list senders/subjects.
        if should_skip_email(sender_email, subject):
            LOGGER.info("Filtered (skip list): %s | %s", sender_email, subject)
            _log_email_decision(
                from_email=sender_email,
                subject=subject,
                skipped=True,
                is_real_estate=False,
                reason="skip list matched",
            )
            try:
                mods = {"removeLabelIds": ["UNREAD"]}
                if label_id:
                    mods["addLabelIds"] = [label_id]
                service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
            except Exception:
                LOGGER.exception("Failed to mark skip-list email as processed: %s", msg_id)
            return

        # Strict AI classification BEFORE any AI extraction / lead creation.
        if preclassification is None:
            LOGGER.info("📧 CHECKING with AI: %s | %s", sender_email, subject)
            is_real_estate, reason = classify_with_ai(sender_email, subject, body)
        else:
            is_real_estate, reason = preclassification
        _log_email_decision(
            from_email=sender_email,
            subject=subject,
            skipped=False,
            is_real_estate=is_real_estate,
            reason=reason,
        )
        if not is_real_estate:
            try:
                mods = {"removeLabelIds": ["UNREAD"]}
                if label_id:
                    mods["addLabelIds"] = [label_id]
                service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
            except Exception:
                LOGGER.exception("Failed to mark not-real-estate email as processed: %s", msg_id)
            return

        # Fallback AI payload so downstream logic is safe even if extraction fails.
        ai_info: dict = {
            "name": sender_name or "Unknown",
            "email": sender_email,
            "phone": None,
            "budget": None,
            "budget_min": None,
            "budget_max": None,
            "timeline": None,
            "location": None,
            "location_preference": None,
            "property_type": None,
            "bedrooms": None,
            "urgency": "warm",
            "notes": f"Subject: {subject}",
        }

        # --- Save lead to DB ---
        qualifying_questions_text = ""
        missing_info_keys: list[str] = []
        qualification_status = "unqualified"
        suggestion_section = ""
        lead_id: Optional[int] = None
        db: Session = SessionLocal()
        try:
            # AI extraction
            ai_info = extract_lead_info_with_ai(sender_email, sender_name, subject, body)
            lead_qualifier = LeadQualifier()
            qualification_input = {
                "subject": subject,
                "body": body,
                "notes": ai_info.get("notes"),
                "classification_notes": ai_info.get("notes"),
                "budget": ai_info.get("budget"),
                "budget_min": ai_info.get("budget_min"),
                "budget_max": ai_info.get("budget_max"),
                "timeline": ai_info.get("timeline"),
                "phone": ai_info.get("phone"),
                "location_preference": ai_info.get("location_preference") or ai_info.get("location"),
                "property_type": ai_info.get("property_type"),
            }
            qualification_score = lead_qualifier.calculate_lead_score(qualification_input)
            temperature = lead_qualifier.classify_temperature(qualification_score)
            qualification_status = lead_qualifier.get_qualification_status(qualification_input)
            missing_info_keys = lead_qualifier.identify_missing_info(qualification_input)
            should_ask = lead_qualifier.should_ask_questions(qualification_score, qualification_status)
            if should_ask and missing_info_keys:
                qualifying_questions_text = lead_qualifier.generate_qualifying_questions(missing_info_keys)
                LOGGER.info("❓ Asking qualifying questions: %s", missing_info_keys)
            else:
                qualifying_questions_text = ""

            matcher = PropertyMatcher()
            objection = matcher.detect_objection(body)
            lead_stage = db_models.FollowUpStage.NEW_INQUIRY.value
            if objection:
                LOGGER.info(
                    "🚨 Objection detected: %s (severity: %s)",
                    objection["type"],
                    objection["severity"],
                )
                alternatives = matcher.find_alternatives(
                    lead_budget=ai_info.get("budget_min") or ai_info.get("budget_max") or ai_info.get("budget"),
                    current_location=ai_info.get("location_preference") or ai_info.get("location"),
                    objection_type=objection["type"],
                    bedrooms=ai_info.get("bedrooms"),
                )
                if alternatives:
                    suggestion_text = matcher.generate_suggestion_email(
                        lead_name=sender_name or ai_info.get("name") or "there",
                        objection=objection,
                        alternatives=alternatives,
                    )
                    suggestion_section = _strip_opening_greeting(suggestion_text) + "\n\n"
                    lead_stage = db_models.FollowUpStage.NEGOTIATION.value
                    LOGGER.info("💡 Suggesting %d alternatives", len(alternatives))

            LOGGER.info(
                "🧠 Lead qualification: score=%s temperature=%s status=%s missing=%s",
                qualification_score,
                temperature,
                qualification_status,
                missing_info_keys,
            )
            lead_data = {
                "name": sender_name,
                "email": sender_email,
                "notes": f"Subject: {subject}\nBody: {body}",
                "source_channel": SourceChannelEnum.GMAIL,
                "source_identifier": sender_email,
                "is_real_estate_related": 1,
                "classification_notes": ai_info.get("notes"),
                "timeline": ai_info.get("timeline"),
                "status": temperature,
                "temperature": temperature,
                "qualification_score": qualification_score,
                "qualification_status": qualification_status,
                "missing_info": missing_info_keys,
                "current_stage": lead_stage,
                "stage_changed_at": datetime.utcnow(),
                "last_contact_at": datetime.utcnow(),
            }
            # Optionally add budget/location if present
            if ai_info.get("budget_min") is not None:
                lead_data["budget_min"] = ai_info["budget_min"]
            if ai_info.get("budget_max") is not None:
                lead_data["budget_max"] = ai_info["budget_max"]
            if ai_info.get("location"):
                lead_data["preferred_neighborhoods"] = ai_info["location"]
            lead_data["is_real_estate_related"] = (
                True if lead_data.get("is_real_estate_related") else False
            )  # Ensure boolean conversion
            lead = crud.create_lead(db, **lead_data)
            lead_id = lead.id
            LOGGER.info(f"Saved lead to DB: id={lead.id}, email={lead.email}, status={lead.status}, notes={lead.classification_notes}")
            # Save inbound email into unified conversation log.
            try:
                crud.create_conversation_message(
                    db,
                    lead_id=lead_id,
                    type="email_inbound",
                    channel="gmail",
                    direction="inbound",
                    sender="lead",
                    subject=subject or None,
                    content=body or "",
                    metadata={"gmail_message_id": msg_id},
                )
            except Exception:
                LOGGER.exception("Failed to save inbound Gmail conversation for lead_id=%s msg_id=%s", lead_id, msg_id)
        except Exception as e:
            LOGGER.error(f"Failed to save lead to DB: {e}")
        finally:
            db.close()

        # Q&A section for common real-estate questions (multi-question aware)
        qa_section = ""
        qa_agent = PropertyQAAgent(logger=LOGGER)
        if qa_agent.has_question(body):
            qa_lead_info = {
                "name": sender_name or ai_info.get("name"),
                "email": sender_email,
                "location_preference": ai_info.get("location_preference") or ai_info.get("location"),
                "property_type": ai_info.get("property_type"),
                "timeline": ai_info.get("timeline"),
                "budget": ai_info.get("budget"),
                "phone": ai_info.get("phone"),
            }
            questions = _extract_questions(body)
            if not questions:
                questions = [body.strip().splitlines()[0][:160] + "?"]

            qa_lines: list[str] = []
            for question in questions:
                question_type = qa_agent.detect_question_type(question)
                LOGGER.info("❓ Detected question type: %s | %s", question_type, question)
                if question_type == "viewing":
                    continue
                qa_answer = qa_agent.answer_question(question_type, question, qa_lead_info)
                LOGGER.info("💬 Generated QA answer: %s", qa_answer[:180])
                qa_lines.append(f"Q: {question}\nA: {qa_answer}")

            if qa_lines:
                qa_section = (
                    "Thanks for your inquiry. Let me answer your questions:\n\n"
                    + "\n\n".join(qa_lines)
                    + "\n\n"
                )
            if qa_agent.follow_up_tasks:
                LOGGER.info("📌 QA follow-up tasks created: %d", len(qa_agent.follow_up_tasks))

        # Qualification follow-up section
        qualification_section = ""
        if qualifying_questions_text and qualification_status != "fully_qualified":
            qualification_section = (
                f"{qualifying_questions_text}\n\n"
            )

        # Try auto-booking for explicit viewing/meeting requests
        booking_section = ""
        booking_confirmed = False
        booking_property_address = (
            ai_info.get("location_preference")
            or ai_info.get("location")
            or "Property address to be confirmed"
        )
        if _has_booking_intent(subject, body):
            requested_dt = _extract_requested_datetime(subject, body, ai_info)
            if requested_dt:
                calendar = CalendarService()
                LOGGER.info("📅 Booking intent detected; requested time: %s", requested_dt.isoformat())
                is_available = calendar.check_availability(requested_dt, duration_minutes=30)
                LOGGER.info("📅 Availability check result: %s", is_available)
                if is_available:
                    booking_result = calendar.create_booking(
                        name=sender_name or ai_info.get("name") or "Client",
                        email=sender_email,
                        start_time=requested_dt,
                        property_address=booking_property_address,
                        phone=ai_info.get("phone"),
                        notes="Auto-booked from Gmail lead monitor",
                    )
                    if booking_result.get("success"):
                        booking_uid = booking_result.get("booking_uid", "")
                        booking_link = (
                            f"https://cal.com/bookings/{booking_uid}"
                            if booking_uid
                            else "Booking link unavailable"
                        )
                        booking_section = (
                            f"Great news! I've scheduled your property viewing.\n\n"
                            f"📍 Property Address: {booking_property_address}\n"
                            f"📅 Date: {requested_dt.strftime('%A, %B %d, %Y')}\n"
                            f"⏰ Time: {requested_dt.strftime('%I:%M %p')}\n"
                            f"🔗 Booking Confirmation: {booking_link}\n\n"
                            "Please confirm this works for you. "
                            "If you need any changes, just reply and I will update it.\n\n"
                        )
                        booking_confirmed = True
                        _log_ai_action(
                            lead_id=lead_id,
                            action_type="appointment_booked",
                            description=(
                                f"Auto-booked viewing for {requested_dt.isoformat()} "
                                f"at {booking_property_address}"
                            ),
                            status="completed",
                            scheduled_time=requested_dt,
                            completed_time=datetime.utcnow(),
                        )
                        LOGGER.info("✅ Cal.com booking created: %s", booking_result.get("booking_uid"))
                    else:
                        LOGGER.warning("⚠️ Booking attempt failed: %s", booking_result.get("error"))
                        booking_section = (
                            "I checked availability but couldn't finalize the booking right now. "
                            "Please reply to confirm your preferred time and we'll lock it in manually.\n\n"
                        )
                        _log_ai_action(
                            lead_id=lead_id,
                            action_type="appointment_booking_attempt",
                            description=f"Booking attempt failed: {booking_result.get('error', 'unknown error')}",
                            status="failed",
                            scheduled_time=requested_dt,
                            completed_time=datetime.utcnow(),
                        )
                else:
                    alternatives = calendar.get_available_slots(requested_dt.date(), count=3)
                    if alternatives:
                        alt_lines = "\n".join(
                            (
                                f"- {slot.strftime('%A, %B %d at %I:%M %p UTC')} | "
                                f"{_build_slot_booking_link(slot, calendar.event_type_id)}"
                            )
                            for slot in alternatives[:3]
                        )
                        booking_section = (
                            "Thank you for your preferred viewing time. "
                            f"Unfortunately, {requested_dt.strftime('%A, %B %d at %I:%M %p')} is unavailable.\n\n"
                            "Here are 3 alternative slots you can book directly:\n"
                            f"{alt_lines}\n\n"
                            "Please reply with your preferred option and I will confirm immediately.\n\n"
                        )
                    else:
                        booking_section = (
                            "That requested time is currently unavailable. "
                            "Please share another preferred date/time and I will check again.\n\n"
                        )
            else:
                booking_section = (
                    "I can schedule this for you, but I need an exact date and time "
                    "(example: 'tomorrow at 2 PM').\n\n"
                )

        # Compose a professional personalized reply via shared formatter
        message = (
            f"Thanks for reaching out to RealtyFlow AI. I received your message regarding '{subject}'.\n\n"
            f"{qa_section}"
            f"{qualification_section}"
            f"{suggestion_section}"
            f"{booking_section}"
            "For reference, here is a summary of your request:\n"
            f"{body[:1000]}\n\n"
            "Please let me know if you have any questions."
        )
        reply_text = format_general_response(
            lead_name=sender_name or "there",
            message=message,
        )

        # Follow-up and stage tracking workflow
        if lead_id is not None:
            follow_db = SessionLocal()
            follow_service = FollowUpService(db=follow_db, logger=LOGGER)
            try:
                # They replied, so cancel old pending follow-ups.
                follow_service.cancel_pending_follow_ups(lead_id)

                new_stage = _infer_stage_from_email(subject, body, booking_confirmed)
                follow_service.update_lead_stage(lead_id, new_stage)
            except Exception:
                LOGGER.exception("Follow-up stage/schedule update failed for lead_id=%s", lead_id)
            finally:
                follow_service.close()


        # Dry-run mode: log but do not send
        dry_run = False
        try:
            dry_run = bool(getattr(settings, "GMAIL_DRY_RUN", False))
        except Exception:
            dry_run = False

        if dry_run:
            LOGGER.info(f"[DRY RUN] Would reply to {sender_email} (msg %s) with subject 'Re: {subject}'. Body preview: {reply_text[:120]!r}")
        else:
            # Try sending reply via Gmail API
            sent_ok = False
            provider = "unknown"
            try:
                _, send_email, _ = _get_gmail_fns()
                sent_ok = send_email(sender_email, f"Re: {subject}", reply_text)
                if sent_ok:
                    provider = "gmail_api"
            except Exception:
                LOGGER.exception("Gmail API send failed for message %s; will try SMTP fallback", msg_id)

            # Fallback to SMTP if needed and if app password is configured
            if not sent_ok:
                app_pw = settings.GMAIL_APP_PASSWORD
                if app_pw:
                    _, _, send_email_smtp = _get_gmail_fns()
                    smtp_result = send_email_smtp(
                        smtp_host="smtp.gmail.com",
                        smtp_port=587,
                        username=settings.GMAIL_ADDRESS,
                        app_password=app_pw,
                        to=sender_email,
                        subject=f"Re: {subject}",
                        body=reply_text,
                    )
                    if smtp_result.get("status") == "OK":
                        sent_ok = True
                        provider = "smtp"

            if not sent_ok:
                LOGGER.error("Failed to send reply for message %s to %s", msg_id, sender_email)
                _log_ai_action(
                    lead_id=lead_id,
                    action_type="email_reply",
                    description=f"Failed to send reply email for Gmail message {msg_id}",
                    status="failed",
                    completed_time=datetime.utcnow(),
                )
                return
            _log_ai_action(
                lead_id=lead_id,
                action_type="email_reply",
                description=f"Sent reply email for Gmail message {msg_id}",
                status="completed",
                completed_time=datetime.utcnow(),
            )

        # Save outbound reply (or intended reply in dry-run) into unified conversation log.
        if lead_id is not None:
            conv_db: Session = SessionLocal()
            try:
                crud.create_conversation_message(
                    conv_db,
                    lead_id=lead_id,
                    type="email_outbound",
                    channel="gmail",
                    direction="outbound",
                    sender="ai",
                    subject=(f"Re: {subject}" if subject else None),
                    content=reply_text,
                    metadata={
                        "in_reply_to_gmail_message_id": msg_id,
                        "provider": ("dry_run" if dry_run else provider),
                        "dry_run": bool(dry_run),
                    },
                )
            except Exception:
                LOGGER.exception("Failed to save outbound Gmail conversation for lead_id=%s msg_id=%s", lead_id, msg_id)
            finally:
                conv_db.close()


        # Mark message processed: add label and remove UNREAD
        mods = {"removeLabelIds": ["UNREAD"]}
        if label_id:
            mods["addLabelIds"] = [label_id]

        service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
        LOGGER.info("Processed and labeled message %s from %s", msg_id, sender_email)

    except HttpError as he:
        LOGGER.exception("Gmail API error processing message %s: %s", msg_id, he)
    except Exception:
        LOGGER.exception("Unexpected error processing message %s", msg_id)


def poll_once(max_results: int = 10) -> None:
    """Poll inbox once and process unread messages up to max_results."""
    # Prefer IMAP in production when configured.
    mode = (os.environ.get("GMAIL_READ_MODE") or os.environ.get("MAIL_READ_MODE") or "").strip().lower()
    if mode == "imap":
        return poll_once_imap(max_results=max_results)

    authenticate_gmail, _, _ = _get_gmail_fns()
    service = authenticate_gmail()
    if service is None:
        LOGGER.error("Cannot authenticate to Gmail; aborting poll")
        return

    label_id = ensure_label(service, PROCESSED_LABEL)

    try:
        res = service.users().messages().list(userId="me", q="is:unread", maxResults=max_results).execute()
        messages = res.get("messages", []) or []
        if not messages:
            LOGGER.info("No unread messages found")
            return

        LOGGER.info("Found %d unread messages", len(messages))
        settings = get_settings()
        dry_run = bool(getattr(settings, "GMAIL_DRY_RUN", False)) or bool(os.environ.get("GMAIL_DRY_RUN", "").lower() in ["1", "true", "yes"])

        for m in messages:
            msg_id = m.get("id")
            # Fetch full message
            msg = service.users().messages().get(userId="me", id=msg_id, format="full").execute()
            payload = msg.get("payload", {})
            headers = {h.get("name"): h.get("value") for h in payload.get("headers", [])}
            from_header = headers.get("From", "")
            subject = headers.get("Subject", "")
            # Parse sender email
            sender_email = from_header
            if "<" in from_header and ">" in from_header:
                try:
                    sender_email = from_header.rsplit("<", 1)[1].strip().strip("> ")
                except Exception:
                    pass
            # Extract body text
            body = extract_email_body(payload)
            body_length = len(body or "")
            body_preview = (body or "").replace("\n", " ").strip()[:120]
            LOGGER.info("📧 Email body length: %d characters", body_length)
            LOGGER.info("📧 Body preview: %s", body_preview or "(empty)")

            # --- Filtering logic ---
            if should_skip_email(sender_email, subject):
                LOGGER.info("⏭️  SKIPPED (automated/spam): %s | %s", sender_email, subject)
                LOGGER.info("❌ Filtered (skip list): %s | %s", sender_email, subject)
                _log_email_decision(
                    from_email=sender_email,
                    subject=subject,
                    skipped=True,
                    is_real_estate=False,
                    reason="skip list matched",
                )
                try:
                    mods = {"removeLabelIds": ["UNREAD"]}
                    if label_id:
                        mods["addLabelIds"] = [label_id]
                    service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
                except Exception as e:
                    LOGGER.error(f"Failed to mark skip-list as processed: {e}")
                continue
            if is_spam_or_automated(sender_email, subject, body):
                LOGGER.info("⏭️  SKIPPED (automated/spam): %s | %s", sender_email, subject)
                LOGGER.info(f"❌ Filtered (spam): {sender_email} | {subject}")
                _log_email_decision(
                    from_email=sender_email,
                    subject=subject,
                    skipped=False,
                    is_real_estate=False,
                    reason="spam/automated filter matched",
                )
                try:
                    mods = {"removeLabelIds": ["UNREAD"]}
                    if label_id:
                        mods["addLabelIds"] = [label_id]
                    service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
                except Exception as e:
                    LOGGER.error(f"Failed to mark spam as processed: {e}")
                continue

            LOGGER.info("📧 CHECKING with AI: %s | %s", sender_email, subject)
            is_real_estate, reason = classify_with_ai(sender_email, subject, body)
            _log_email_decision(
                from_email=sender_email,
                subject=subject,
                skipped=False,
                is_real_estate=is_real_estate,
                reason=reason,
            )
            if not is_real_estate:
                try:
                    mods = {"removeLabelIds": ["UNREAD"]}
                    if label_id:
                        mods["addLabelIds"] = [label_id]
                    service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
                except Exception as e:
                    LOGGER.error(f"Failed to mark not-real-estate as processed: {e}")
                continue

            LOGGER.info("✅ Real estate lead detected: %s", subject)
            if dry_run:
                LOGGER.info(f"[DRY RUN] Would process and reply to: {sender_email} | {subject} | {body[:100]!r}")
                try:
                    mods = {"removeLabelIds": ["UNREAD"]}
                    if label_id:
                        mods["addLabelIds"] = [label_id]
                    service.users().messages().modify(userId="me", id=msg_id, body=mods).execute()
                except Exception as e:
                    LOGGER.error(f"Failed to mark dry-run as processed: {e}")
                continue

            # Actually process (call process_message)
            process_message(service, msg_id, label_id, preclassification=(is_real_estate, reason))

    except HttpError as he:
        LOGGER.exception("Gmail API error during poll: %s", he)
    except Exception:
        LOGGER.exception("Unexpected error during poll")


def monitor_forever(poll_interval: int = 60):
    LOGGER.info("Starting Gmail lead monitor; polling every %s seconds", poll_interval)
    try:
        while True:
            poll_once()
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        LOGGER.info("Lead monitor interrupted by user; exiting")


if __name__ == "__main__":
    settings = get_settings()
    interval = getattr(settings, "GMAIL_POLL_INTERVAL", 60)
    monitor_forever(poll_interval=int(interval))
