"""
Quick regression checks for strict skip-list filtering in lead_monitor.

Run from the `backend` directory:

    python3 test_lead_monitor_skip.py
"""

import os
import sys


def _ensure_backend_symlink() -> None:
    """
    This repo often runs with `ln -sfn . backend` (see deploy.md) so imports like
    `backend.services.*` resolve. Make the same layout for local script runs.
    """
    here = os.path.abspath(os.path.dirname(__file__))
    link_path = os.path.join(here, "backend")
    if os.path.islink(link_path) or os.path.exists(link_path):
        return
    try:
        os.symlink(here, link_path)
    except OSError:
        # If symlinks are not permitted, callers can still set PYTHONPATH manually.
        pass


_ensure_backend_symlink()
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.services.lead_monitor import should_skip_email  # noqa: E402


def main() -> None:
    # Evidence case: bank statement sender and subject
    assert should_skip_email(
        "UBA.Estatement@ubagroup.com",
        "Re: MY Bank Statement from 01-Oct-2021 to 31-Oct-2021",
    )

    # Automated senders
    assert should_skip_email("no-reply@someapp.com", "Welcome")
    assert should_skip_email("mailer-daemon@googlemail.com", "Delivery Status Notification")

    # Social notifications
    assert should_skip_email("notify@twitter.com", "New login detected")

    # Real lead should not match skip list
    assert not should_skip_email("buyer@gmail.com", "Looking to rent a 2 bedroom apartment in Lekki")

    print("OK: should_skip_email() regression checks passed.")


if __name__ == "__main__":
    main()
