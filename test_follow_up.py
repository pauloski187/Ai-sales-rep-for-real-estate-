"""
Test script for follow-up system
Run with: python backend/test_follow_up.py
"""

import os
import subprocess
import traceback
from datetime import datetime, timedelta

from backend.database.connection import SessionLocal
from backend.database.models import FollowUp, Lead, FollowUpStatus
from backend.services.follow_up_service import FollowUpService


def test_1_list_all_leads_with_stages():
    """Show all leads and their current stages."""
    print("\n" + "=" * 60)
    print("TEST 1: List All Leads with Stages")
    print("=" * 60)

    db = SessionLocal()
    try:
        leads = db.query(Lead).order_by(Lead.created_at.desc()).limit(10).all()

        if not leads:
            print("No leads found in database")
            return

        print(f"Found {len(leads)} leads:\n")

        for lead in leads:
            print(f"Lead ID: {lead.id}")
            print(f"  Name: {lead.name}")
            print(f"  Email: {lead.email}")
            print(f"  Stage: {lead.current_stage}")
            print(f"  Last Contact: {lead.last_contact_at}")
            print(f"  Next Follow-up: {lead.next_follow_up_at}")
            print(f"  Created: {lead.created_at}")
            print()

    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()


def test_2_list_pending_followups():
    """Show all pending follow-ups."""
    print("\n" + "=" * 60)
    print("TEST 2: List Pending Follow-Ups")
    print("=" * 60)

    db = SessionLocal()
    try:
        follow_ups = (
            db.query(FollowUp)
            .filter(FollowUp.status == FollowUpStatus.PENDING.value)
            .order_by(FollowUp.scheduled_at)
            .all()
        )

        if not follow_ups:
            print("No pending follow-ups found")
            return

        print(f"Found {len(follow_ups)} pending follow-ups:\n")

        for fu in follow_ups:
            lead = fu.lead
            time_until = (fu.scheduled_at - datetime.utcnow()).total_seconds() / 3600

            print(f"Follow-Up ID: {fu.id}")
            print(f"  Lead: {getattr(lead, 'name', None)} ({getattr(lead, 'email', None)})")
            print(f"  Type: {fu.follow_up_type}")
            print(f"  Scheduled: {fu.scheduled_at}")
            print(f"  Time until due: {time_until:.1f} hours")
            print(f"  Template: {fu.message_template}")
            print()

    except Exception as e:
        print(f"Error: {e}")
    finally:
        db.close()


def test_3_force_send_next_followup():
    """Force the next pending follow-up to send immediately."""
    print("\n" + "=" * 60)
    print("TEST 3: Force Send Next Follow-Up")
    print("=" * 60)

    db = SessionLocal()
    try:
        follow_up = (
            db.query(FollowUp)
            .filter(FollowUp.status == FollowUpStatus.PENDING.value)
            .order_by(FollowUp.scheduled_at)
            .first()
        )

        if not follow_up:
            print("No pending follow-ups found to send")
            return

        lead = follow_up.lead

        print("Selected follow-up:")
        print(f"   ID: {follow_up.id}")
        print(f"   Lead: {getattr(lead, 'name', None)} ({getattr(lead, 'email', None)})")
        print(f"   Type: {follow_up.follow_up_type}")
        print(f"   Originally scheduled: {follow_up.scheduled_at}")

        response = input("\nSend this follow-up now? (yes/no): ")
        if response.lower() != "yes":
            print("Cancelled")
            return

        follow_up.scheduled_at = datetime.utcnow() - timedelta(minutes=1)
        db.commit()
        print("Updated scheduled_at to make it due now")

        service = FollowUpService(db)
        success = service.send_follow_up(follow_up.id)

        if success:
            print("Follow-up sent successfully")
            print(f"   Check {getattr(lead, 'email', None)} for the email")
            print("   Subject: Following up on your property inquiry")
        else:
            print("Failed to send follow-up")

    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
    finally:
        db.close()


def test_4_create_test_followup():
    """Create a test follow-up for the most recent lead."""
    print("\n" + "=" * 60)
    print("TEST 4: Create Test Follow-Up")
    print("=" * 60)

    db = SessionLocal()
    try:
        lead = db.query(Lead).order_by(Lead.created_at.desc()).first()

        if not lead:
            print("No leads found")
            return

        print("Creating test follow-up for:")
        print(f"   Lead: {lead.name} ({lead.email})")

        service = FollowUpService(db)
        follow_up = service.create_follow_up(
            lead_id=lead.id,
            follow_up_type="no_response",
            days_delay=0,
        )

        follow_up.scheduled_at = datetime.utcnow() + timedelta(minutes=1)
        db.commit()

        print("Test follow-up created")
        print(f"   ID: {follow_up.id}")
        print(f"   Scheduled for: {follow_up.scheduled_at}")
        print("   Run Test 3 to send it immediately")

    except Exception as e:
        print(f"Error: {e}")
        traceback.print_exc()
    finally:
        db.close()


def test_5_check_scheduler_status():
    """Check if follow-up scheduler is working."""
    print("\n" + "=" * 60)
    print("TEST 5: Check Scheduler Status")
    print("=" * 60)

    pid_file = "follow_up_scheduler.pid"
    log_file = "follow_ups.log"

    if os.path.exists(pid_file):
        with open(pid_file, "r", encoding="utf-8") as f:
            pid = f.read().strip()
        print(f"Scheduler PID file found: {pid}")

        try:
            result = subprocess.run(["ps", "-p", pid], capture_output=True, text=True)
            if result.returncode == 0:
                print(f"Scheduler process is running (PID: {pid})")
            else:
                print(f"Scheduler process not found (PID: {pid})")
        except Exception as e:
            print(f"Could not check process: {e}")
    else:
        print("Scheduler PID file not found")
        print("Start with: nohup python -m backend.run_follow_up_scheduler > follow_ups.log 2>&1 &")

    if os.path.exists(log_file):
        print(f"\nLog file found: {log_file}")
        print("Last 10 lines:")
        with open(log_file, "r", encoding="utf-8") as f:
            lines = f.readlines()
        for line in lines[-10:]:
            print(f"  {line.rstrip()}")
    else:
        print(f"\nLog file not found: {log_file}")


def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("FOLLOW-UP SYSTEM TEST SUITE")
    print("=" * 60)

    tests = [
        ("1", "List all leads with stages", test_1_list_all_leads_with_stages),
        ("2", "List pending follow-ups", test_2_list_pending_followups),
        ("3", "Force send next follow-up", test_3_force_send_next_followup),
        ("4", "Create test follow-up", test_4_create_test_followup),
        ("5", "Check scheduler status", test_5_check_scheduler_status),
    ]

    print("\nAvailable tests:")
    for num, desc, _ in tests:
        print(f"  {num}. {desc}")
    print("  all - Run all tests")
    print("  q - Quit")

    while True:
        choice = input("\nSelect test (1-5, all, q): ").strip().lower()

        if choice == "q":
            break
        if choice == "all":
            for _, _, test_func in tests:
                test_func()
            continue

        for num, _, test_func in tests:
            if choice == num:
                test_func()
                break
        else:
            print("Invalid choice")


if __name__ == "__main__":
    main()
