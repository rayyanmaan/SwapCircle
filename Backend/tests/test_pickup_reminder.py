"""Pickup reminder: 6 PM the day before and one hour before an agreed pickup.

Every test calls run_due_reminders / run_scheduled_jobs directly with a fixed
time. The scheduler itself is never started.
"""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from services import pickup_reminder_service, scheduler as scheduler_module
from services.pickup_deadline_service import to_iso
from services.pickup_reminder_service import (
    DAY_BEFORE,
    HOUR_BEFORE,
    clock_text,
    reminder_window,
    run_due_reminders,
)
from services.scheduler import build_scheduler, run_scheduled_jobs, start_scheduler
from tests.swap_world import SwapWorld


def run(coro):
    return asyncio.run(coro)


def _at(days=2, hour=14):
    base = datetime.now() + timedelta(days=days)
    return base.replace(hour=hour, minute=0, second=0, microsecond=0)


@pytest.fixture
def world():
    with SwapWorld(item_credits=3.0) as w:
        yield w


def _agree(world, request_id, conversation_id, when, spot="Library entrance"):
    res = world.call(
        "POST",
        f"/conversations/{conversation_id}/pickup",
        "buyer",
        json={"time": when.strftime("%Y-%m-%dT%H:%M"), "spot": spot},
    )
    assert res.status_code == 201, res.text
    res = world.call(
        "POST", f"/conversations/{conversation_id}/pickup/{res.json()['id']}/accept", "owner"
    )
    assert res.status_code == 200, res.text


@pytest.fixture
def agreed(world):
    """An approved swap with a pickup agreed for 2 days from now at 2 PM."""
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    res = world.call("POST", "/conversations", "buyer", json={"item_id": world.item_id})
    conversation_id = res.json()["id"]
    pickup = _at(2)
    _agree(world, request_id, conversation_id, pickup)
    world.notify_mock.reset_mock()
    return world, request_id, conversation_id, pickup


def _reminders(world):
    return [
        c.kwargs
        for c in world.notify_mock.call_args_list
        if c.kwargs.get("event_type") == "pickup_reminder"
    ]


def _emails(mock):
    """(to, subject, body) of each email sent."""
    return [c.args[:3] for c in mock.call_args_list]


def _day_before(pickup):
    return reminder_window(DAY_BEFORE, pickup)[0]


def _hour_before(pickup):
    return pickup - timedelta(hours=1)


# ---- timing --------------------------------------------------------------------------


def test_reminder_windows():
    pickup = datetime(2027, 1, 14, 14, 0)
    assert reminder_window(DAY_BEFORE, pickup) == (
        datetime(2027, 1, 13, 18, 0),
        datetime(2027, 1, 14, 0, 0),
    )
    assert reminder_window(HOUR_BEFORE, pickup) == (datetime(2027, 1, 14, 13, 0), pickup)


def test_clock_text():
    assert clock_text(datetime(2027, 1, 14, 14, 0)) == "2:00 PM"
    assert clock_text(datetime(2027, 1, 14, 9, 30)) == "9:30 AM"
    assert clock_text(datetime(2027, 1, 14, 0, 5)) == "12:05 AM"
    assert clock_text(datetime(2027, 1, 14, 12, 0)) == "12:00 PM"


def test_nothing_is_due_before_6_pm_the_day_before(agreed, activity_email_mock):
    world, _, _, pickup = agreed
    activity_email_mock.reset_mock()
    assert run(run_due_reminders(_day_before(pickup) - timedelta(minutes=1))) == []
    assert _reminders(world) == []
    activity_email_mock.assert_not_called()


# ---- each reminder once, to both people ----------------------------------------------------


def test_a_pickup_gets_two_reminders_per_person_each_once(agreed, activity_email_mock):
    world, request_id, _, pickup = agreed
    activity_email_mock.reset_mock()

    # The job every 15 minutes from the afternoon before until after the pickup,
    # with each run repeated, as an overlapping or retried run would.
    now = _day_before(pickup) - timedelta(hours=2)
    while now < pickup + timedelta(hours=2):
        run(run_due_reminders(now))
        run(run_due_reminders(now))
        now += timedelta(minutes=15)

    reminders = _reminders(world)
    assert sorted((r["user_id"], r["metadata"]["reminder"]) for r in reminders) == [
        ("buyer", DAY_BEFORE),
        ("buyer", HOUR_BEFORE),
        ("owner", DAY_BEFORE),
        ("owner", HOUR_BEFORE),
    ]
    assert sorted(to for to, _, _ in _emails(activity_email_mock)) == [
        "buyer@example.com",
        "buyer@example.com",
        "owner@example.com",
        "owner@example.com",
    ]
    accepted = world.swap_doc(request_id)["accepted_pickup_message_id"]
    assert world.swap_doc(request_id)["reminders_sent"] == {
        DAY_BEFORE: accepted,
        HOUR_BEFORE: accepted,
    }


def test_the_day_before_reminder_reads_like_the_prd(agreed, activity_email_mock):
    world, request_id, conversation_id, pickup = agreed
    activity_email_mock.reset_mock()

    sent = run(run_due_reminders(_day_before(pickup) + timedelta(minutes=5)))

    assert sent == [(request_id, DAY_BEFORE)]
    by_user = {r["user_id"]: r for r in _reminders(world)}
    assert by_user["buyer"]["message"] == "Pickup tomorrow at 2:00 PM, Library entrance, with Owner, for Olive jacket."
    assert by_user["owner"]["message"] == "Pickup tomorrow at 2:00 PM, Library entrance, with Buyer, for Olive jacket."
    for r in by_user.values():
        assert r["metadata"]["conversation_id"] == conversation_id
        assert r["metadata"]["item_title"] == "Olive jacket"
        assert r["request_id"] == request_id
    emails = {to: (subject, body) for to, subject, body in _emails(activity_email_mock)}
    subject, body = emails["buyer@example.com"]
    assert subject == "Tomorrow at 2:00 PM: picking up Olive jacket"
    assert "Library entrance" in body and "Owner" in body
    assert f"/messages/{conversation_id}" in body
    assert "Buyer" in emails["owner@example.com"][1]


def test_the_hour_before_reminder_reads_like_the_prd(agreed, activity_email_mock):
    world, request_id, conversation_id, pickup = agreed
    activity_email_mock.reset_mock()

    sent = run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5)))

    # The day-before reminder can no longer say "tomorrow", so only this one goes out
    assert sent == [(request_id, HOUR_BEFORE)]
    by_user = {r["user_id"]: r for r in _reminders(world)}
    assert by_user["buyer"]["message"] == "Pickup in 1 hour (2:00 PM) at Library entrance with Owner, for Olive jacket."
    assert by_user["owner"]["message"] == "Pickup in 1 hour (2:00 PM) at Library entrance with Buyer, for Olive jacket."
    emails = {to: (subject, body) for to, subject, body in _emails(activity_email_mock)}
    subject, body = emails["owner@example.com"]
    assert subject == "In 1 hour: Olive jacket at Library entrance"
    assert "2:00 PM" in body and "Buyer" in body
    assert f"/messages/{conversation_id}" in body


# ---- a new pickup time gets its own reminders ---------------------------------------------


def test_changing_the_pickup_time_sends_reminders_for_the_new_time(agreed):
    world, request_id, conversation_id, pickup = agreed
    run(run_due_reminders(_day_before(pickup) + timedelta(minutes=5)))
    assert len(_reminders(world)) == 2

    later = _at(4, hour=10)
    _agree(world, request_id, conversation_id, later, spot="Student center")
    world.notify_mock.reset_mock()

    # Nothing more for the old time
    run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5)))
    assert _reminders(world) == []

    run(run_due_reminders(_day_before(later) + timedelta(minutes=5)))
    run(run_due_reminders(_hour_before(later) + timedelta(minutes=5)))
    messages = sorted(r["message"] for r in _reminders(world) if r["user_id"] == "buyer")
    assert messages == [
        "Pickup in 1 hour (10:00 AM) at Student center with Owner, for Olive jacket.",
        "Pickup tomorrow at 10:00 AM, Student center, with Owner, for Olive jacket.",
    ]
    accepted = world.swap_doc(request_id)["accepted_pickup_message_id"]
    assert world.swap_doc(request_id)["reminders_sent"] == {
        DAY_BEFORE: accepted,
        HOUR_BEFORE: accepted,
    }


def test_a_new_spot_at_the_same_time_gets_its_own_reminders(agreed):
    world, request_id, conversation_id, pickup = agreed
    run(run_due_reminders(_day_before(pickup) + timedelta(minutes=5)))
    _agree(world, request_id, conversation_id, pickup, spot="Student center")
    world.notify_mock.reset_mock()

    run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5)))

    assert sorted(r["message"] for r in _reminders(world)) == [
        "Pickup in 1 hour (2:00 PM) at Student center with Buyer, for Olive jacket.",
        "Pickup in 1 hour (2:00 PM) at Student center with Owner, for Olive jacket.",
    ]


def test_a_pickup_changed_while_the_job_runs_does_not_send_the_old_spot(agreed):
    """A new spot at the same time is accepted after the job read the swap and
    before it claimed the reminder: nothing goes out for the old spot."""
    world, request_id, _, pickup = agreed
    from services import swap_service

    now = _hour_before(pickup) + timedelta(minutes=10)
    real_update = swap_service.update_swap_request_where
    changed = []

    async def change_plan_first(swap_id, conditions, set_fields=None, unset_fields=None):
        if not changed and any(k.startswith("reminder") for k in (set_fields or {})):
            changed.append(True)
            world.swap_doc(request_id)["pickup_spot"] = "Student center"
        return await real_update(swap_id, conditions, set_fields, unset_fields)

    with patch.object(swap_service, "update_swap_request_where", side_effect=change_plan_first):
        run(run_due_reminders(now))

    assert changed
    assert _reminders(world) == []


# ---- swaps that are no longer approved ----------------------------------------------------


@pytest.mark.parametrize("status", ["cancelled", "completed", "declined_at_pickup", "expired", "rejected"])
def test_swaps_that_are_no_longer_approved_get_no_reminders(agreed, activity_email_mock, status):
    world, request_id, _, pickup = agreed
    world.swap_doc(request_id)["status"] = status
    activity_email_mock.reset_mock()

    run(run_due_reminders(_day_before(pickup) + timedelta(minutes=5)))
    run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5)))

    assert _reminders(world) == []
    activity_email_mock.assert_not_called()


def test_a_completed_swap_gets_no_reminders(agreed):
    world, request_id, _, pickup = agreed
    assert world.confirm(request_id).status_code == 200
    world.notify_mock.reset_mock()

    run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5)))

    assert _reminders(world) == []


def test_a_swap_with_no_agreed_pickup_gets_no_reminders(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    world.notify_mock.reset_mock()

    for days in range(0, 4):
        run(run_due_reminders(datetime.now() + timedelta(days=days)))

    assert _reminders(world) == []


# ---- reminders already past ----------------------------------------------------------------


def test_a_day_before_reminder_already_past_at_acceptance_is_skipped(agreed):
    world, request_id, _, pickup = agreed
    # Accepted at 7 PM the evening before
    world.swap_doc(request_id)["pickup_accepted_at"] = to_iso(_day_before(pickup) + timedelta(hours=1))

    assert run(run_due_reminders(_day_before(pickup) + timedelta(hours=1, minutes=15))) == []
    assert run(run_due_reminders(_hour_before(pickup) + timedelta(minutes=5))) == [
        (request_id, HOUR_BEFORE)
    ]


def test_both_reminders_already_past_at_acceptance_are_skipped(agreed):
    world, request_id, _, pickup = agreed
    world.swap_doc(request_id)["pickup_accepted_at"] = to_iso(pickup - timedelta(minutes=30))

    assert run(run_due_reminders(pickup - timedelta(minutes=20))) == []
    assert _reminders(world) == []


def test_a_reminder_due_exactly_at_acceptance_is_still_sent(agreed):
    world, request_id, _, pickup = agreed
    world.swap_doc(request_id)["pickup_accepted_at"] = to_iso(_hour_before(pickup))

    assert run(run_due_reminders(_hour_before(pickup))) == [(request_id, HOUR_BEFORE)]


def test_a_day_before_reminder_is_not_sent_once_the_pickup_day_starts(agreed):
    """The job didn't run in the evening (the server was down): "tomorrow"
    would be wrong the next morning, so that reminder is dropped."""
    world, _, _, pickup = agreed
    morning = pickup.replace(hour=8)

    assert run(run_due_reminders(morning)) == []


def test_no_reminder_after_the_pickup_time(agreed):
    world, _, _, pickup = agreed
    assert run(run_due_reminders(pickup + timedelta(minutes=1))) == []
    assert _reminders(world) == []


# ---- failures ----------------------------------------------------------------------------


def test_a_failure_before_sending_leaves_the_reminder_for_the_next_run(agreed):
    world, request_id, _, pickup = agreed
    from services import storage_service

    now = _day_before(pickup) + timedelta(minutes=5)
    with patch.object(storage_service, "get_item", AsyncMock(side_effect=RuntimeError("db down"))):
        assert run(run_due_reminders(now)) == []
    assert "reminders_sent" not in world.swap_doc(request_id)

    assert run(run_due_reminders(now + timedelta(minutes=15))) == [(request_id, DAY_BEFORE)]
    assert len(_reminders(world)) == 2


def test_a_failed_email_is_retried_without_repeating_the_in_app_reminders(
    agreed, activity_email_mock
):
    world, request_id, _, pickup = agreed
    now = _day_before(pickup) + timedelta(minutes=5)
    activity_email_mock.reset_mock()
    activity_email_mock.side_effect = OSError("SMTP down")

    assert run(run_due_reminders(now)) == []
    assert sorted(r["user_id"] for r in _reminders(world)) == ["buyer", "owner"]
    assert "reminders_sent" not in world.swap_doc(request_id)

    activity_email_mock.side_effect = None
    activity_email_mock.reset_mock()
    assert run(run_due_reminders(now + timedelta(minutes=15))) == [(request_id, DAY_BEFORE)]
    assert sorted(to for to, _, _ in _emails(activity_email_mock)) == [
        "buyer@example.com",
        "owner@example.com",
    ]
    assert len(_reminders(world)) == 2

    activity_email_mock.reset_mock()
    assert run(run_due_reminders(now + timedelta(minutes=30))) == []
    activity_email_mock.assert_not_called()


def test_a_failed_in_app_reminder_is_retried_without_repeating_the_emails(
    agreed, activity_email_mock
):
    world, request_id, _, pickup = agreed
    now = _hour_before(pickup)
    activity_email_mock.reset_mock()
    world.notify_mock.side_effect = RuntimeError("write failed")

    run(run_due_reminders(now))
    assert len(_emails(activity_email_mock)) == 2

    world.notify_mock.side_effect = None
    world.notify_mock.return_value = {"id": "n1"}
    world.notify_mock.reset_mock()
    assert run(run_due_reminders(now + timedelta(minutes=15))) == [(request_id, HOUR_BEFORE)]

    assert sorted(r["user_id"] for r in _reminders(world)) == ["buyer", "owner"]
    assert len(_emails(activity_email_mock)) == 2


def test_only_the_person_whose_reminder_failed_gets_it_again(agreed):
    world, request_id, _, pickup = agreed
    now = _hour_before(pickup)
    real_notify = world.notify_mock.side_effect

    async def fail_for_owner(**kwargs):
        if kwargs["user_id"] == "owner":
            raise RuntimeError("write failed")
        return {"id": "n1"}

    world.notify_mock.side_effect = fail_for_owner
    run(run_due_reminders(now))
    world.notify_mock.side_effect = real_notify
    world.notify_mock.reset_mock()

    run(run_due_reminders(now + timedelta(minutes=15)))

    assert [r["user_id"] for r in _reminders(world)] == ["owner"]


def test_two_runs_at_once_send_a_reminder_once(agreed):
    """Both runs read the swap before either marks it sent."""
    world, request_id, _, pickup = agreed
    from services import swap_service

    swap = run(swap_service.get_swap_request(request_id))
    first = run(pickup_reminder_service._send_reminder(dict(swap), DAY_BEFORE))
    second = run(pickup_reminder_service._send_reminder(dict(swap), DAY_BEFORE))

    assert (first, second) == (True, False)
    assert len(_reminders(world)) == 2


def test_one_failing_swap_does_not_stop_the_others(world):
    """Two agreed pickups; the first one's lookup fails, the second still goes out."""
    from bson import ObjectId

    first = world.request_swap()
    assert world.approve(first).status_code == 200
    clone = dict(world.swap_doc(first), _id=ObjectId())
    world.db["swap_requests"].docs.append(clone)
    ids = [first, str(clone["_id"])]
    pickup = _at(2)
    for request_id in ids:
        world.swap_doc(request_id).update(
            pickup_time=to_iso(pickup),
            pickup_spot="Library entrance",
            pickup_accepted_at=to_iso(datetime.now()),
        )
    from services import storage_service

    real_get_item = storage_service.get_item
    calls = []

    async def fail_first(item_id):
        calls.append(item_id)
        if len(calls) == 1:
            raise RuntimeError("db down")
        return await real_get_item(item_id)

    with patch.object(storage_service, "get_item", side_effect=fail_first):
        sent = run(run_due_reminders(_day_before(pickup) + timedelta(minutes=5)))

    assert sent == [(ids[1], DAY_BEFORE)]


# ---- the job and the scheduler -----------------------------------------------------------


def test_the_job_runs_reminders_then_deadlines_with_the_same_time():
    order = []
    now = datetime(2027, 1, 14, 18, 0)

    async def reminders(at):
        order.append(("reminders", at))

    async def deadlines(at):
        order.append(("deadlines", at))

    with patch.object(scheduler_module.pickup_reminder_service, "run_due_reminders", side_effect=reminders), \
         patch.object(scheduler_module.pickup_deadline_service, "run_pickup_deadlines", side_effect=deadlines):
        run(run_scheduled_jobs(now))

    assert order == [("reminders", now), ("deadlines", now)]


def test_deadlines_still_run_when_reminders_fail():
    deadlines = AsyncMock()
    with patch.object(
        scheduler_module.pickup_reminder_service,
        "run_due_reminders",
        AsyncMock(side_effect=RuntimeError("boom")),
    ), patch.object(scheduler_module.pickup_deadline_service, "run_pickup_deadlines", deadlines):
        run(run_scheduled_jobs(datetime(2027, 1, 14, 18, 0)))

    deadlines.assert_awaited_once()


def test_the_job_expires_a_swap_without_anyone_opening_the_app(world):
    request_id = world.request_swap()
    assert world.approve(request_id).status_code == 200
    pickup_by = datetime.fromisoformat(world.swap_doc(request_id)["pickup_by"])

    run(run_scheduled_jobs(pickup_by + timedelta(minutes=1)))

    assert world.swap_doc(request_id)["status"] == "expired"
    assert world.balances["buyer"] == 10.0
    assert world.item_doc()["status"] == "available"


def test_the_scheduler_is_off_in_tests():
    assert start_scheduler() is None


def test_the_scheduler_has_one_15_minute_job():
    scheduler = build_scheduler()
    jobs = scheduler.get_jobs()

    assert not scheduler.running
    assert len(jobs) == 1
    assert jobs[0].func is run_scheduled_jobs
    assert jobs[0].trigger.interval == timedelta(minutes=15)
    assert jobs[0].max_instances == 1
