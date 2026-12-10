"""Scheduled work: one job every 15 minutes.

The job sends due pickup reminders, then runs the pickup deadline check, so
swaps expire and overdue pickups are flagged without anyone opening the app,
then emails both people on swaps whose deadline is less than a day away,
then finishes any credit change whose outcome wasn't known at the time.

The scheduler is started in main.py's lifespan when `scheduler_enabled` is
true (the default) and is off in tests, which call the functions directly.
"""

import logging
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config_defaults.settings import settings
from services import credit_followup_service, pickup_deadline_service, pickup_reminder_service

log = logging.getLogger("swapcircle.scheduler")

JOB_ID = "pickup_jobs"
JOB_INTERVAL_MINUTES = 15


async def run_scheduled_jobs(now: Optional[datetime] = None) -> None:
    """Reminders, then deadlines, then deadline emails, then credit
    follow-ups. One failing never stops the others. Deadline emails run after
    expiry, so a swap that just expired never gets one."""
    now = now or datetime.now()
    try:
        await pickup_reminder_service.run_due_reminders(now)
    except Exception as exc:
        log.error("Pickup reminders failed: %s", exc)
    try:
        await pickup_deadline_service.run_pickup_deadlines(now)
    except Exception as exc:
        log.error("Pickup deadlines failed: %s", exc)
    try:
        await pickup_deadline_service.run_deadline_emails(now)
    except Exception as exc:
        log.error("Deadline emails failed: %s", exc)
    try:
        await credit_followup_service.run_credit_followups(now)
    except Exception as exc:
        log.error("Credit follow-ups failed: %s", exc)


def build_scheduler() -> AsyncIOScheduler:
    """A scheduler with the 15-minute job added, not yet started.

    The first run is right away, so a restart doesn't leave reminders waiting
    up to 15 minutes. A slow run is never overlapped by the next one, and runs
    missed while the server was busy are folded into one.
    """
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_scheduled_jobs,
        "interval",
        minutes=JOB_INTERVAL_MINUTES,
        id=JOB_ID,
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(),
        replace_existing=True,
    )
    return scheduler


def start_scheduler() -> Optional[AsyncIOScheduler]:
    """Start the scheduler if it's enabled. Returns it, or None when disabled."""
    if not settings.scheduler_enabled:
        return None
    scheduler = build_scheduler()
    scheduler.start()
    return scheduler


def stop_scheduler(scheduler: Optional[AsyncIOScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
