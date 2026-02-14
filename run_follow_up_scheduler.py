import logging
import os
import time

from backend.services.follow_up_scheduler import process_follow_ups

logging.basicConfig(level=logging.INFO)
LOGGER = logging.getLogger(__name__)

if __name__ == "__main__":
    pid_file = "follow_up_scheduler.pid"
    with open(pid_file, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))
    LOGGER.info("Follow-up scheduler started with PID %s", os.getpid())
    try:
        while True:
            process_follow_ups()
            time.sleep(3600)  # Run every hour
    finally:
        try:
            os.remove(pid_file)
        except FileNotFoundError:
            pass
