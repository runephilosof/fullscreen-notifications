import datetime as dt

from fullscreen_notifications.config import Config
from fullscreen_notifications.eds_source import Event
from fullscreen_notifications.scheduler import Scheduler


def make_config(**overrides):
    defaults = dict(
        excluded_calendar_uids=[],
        poll_interval_seconds=60,
        ignore_all_day_events=True,
        ignore_keywords=[],
    )
    defaults.update(overrides)
    return Config(**defaults)


def make_event(summary="Meeting", start=None, end=None, uid="e1"):
    now = dt.datetime.now().astimezone()
    return Event(uid=uid, summary=summary, start=start or now, end=end, location="")


def test_triggers_event_starting_now():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now - dt.timedelta(seconds=1))
    sched._maybe_trigger(event, now)
    assert triggered == [event]


def test_does_not_trigger_future_event():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now + dt.timedelta(minutes=5))
    sched._maybe_trigger(event, now)
    assert triggered == []


def test_does_not_trigger_same_occurrence_twice():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now - dt.timedelta(seconds=1))
    sched._maybe_trigger(event, now)
    sched._maybe_trigger(event, now)
    assert len(triggered) == 1


def test_skips_event_that_already_ended():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now - dt.timedelta(hours=3), end=now - dt.timedelta(hours=2))
    sched._maybe_trigger(event, now)
    assert triggered == []


def test_skips_all_day_event_when_configured():
    triggered = []
    sched = Scheduler(make_config(ignore_all_day_events=True), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now - dt.timedelta(minutes=1), end=now + dt.timedelta(hours=23))
    sched._maybe_trigger(event, now)
    assert triggered == []


def test_does_not_skip_all_day_event_when_disabled():
    triggered = []
    sched = Scheduler(make_config(ignore_all_day_events=False), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now - dt.timedelta(minutes=1), end=now + dt.timedelta(hours=23))
    sched._maybe_trigger(event, now)
    assert triggered == [event]


def test_skips_event_matching_ignore_keyword():
    triggered = []
    sched = Scheduler(make_config(ignore_keywords=["focus"]), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(summary="Focus time", start=now - dt.timedelta(seconds=1))
    sched._maybe_trigger(event, now)
    assert triggered == []


def test_prune_fired_removes_stale_entries():
    sched = Scheduler(make_config(), lambda e: None)
    now = dt.datetime.now().astimezone()
    sched._fired.add("stale")
    sched._fired_at["stale"] = now - dt.timedelta(days=10)
    sched._prune_fired(now)
    assert "stale" not in sched._fired


def test_prune_fired_keeps_recent_entries():
    sched = Scheduler(make_config(), lambda e: None)
    now = dt.datetime.now().astimezone()
    sched._fired.add("recent")
    sched._fired_at["recent"] = now - dt.timedelta(hours=1)
    sched._prune_fired(now)
    assert "recent" in sched._fired
