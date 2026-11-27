import datetime as dt

from fullscreen_notifications.config import Config
from fullscreen_notifications.eds_source import Event
from fullscreen_notifications.scheduler import Scheduler


def make_config(**overrides):
    defaults = dict(
        excluded_calendar_uids=[],
        poll_interval_seconds=60,
        lead_time_seconds=60,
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


def test_triggers_one_minute_before_start_by_default():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now + dt.timedelta(seconds=59))
    sched._maybe_trigger(event, now)
    assert triggered == [event]


def test_does_not_trigger_before_lead_time():
    triggered = []
    sched = Scheduler(make_config(), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now + dt.timedelta(seconds=61))
    sched._maybe_trigger(event, now)
    assert triggered == []


def test_lead_time_is_configurable():
    triggered = []
    sched = Scheduler(make_config(lead_time_seconds=600), triggered.append)
    now = dt.datetime.now().astimezone()
    soon = make_event(start=now + dt.timedelta(minutes=9), uid="soon")
    later = make_event(start=now + dt.timedelta(minutes=11), uid="later")
    sched._maybe_trigger(soon, now)
    sched._maybe_trigger(later, now)
    assert triggered == [soon]


def test_zero_lead_time_triggers_only_at_start():
    triggered = []
    sched = Scheduler(make_config(lead_time_seconds=0), triggered.append)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now + dt.timedelta(seconds=10))
    sched._maybe_trigger(event, now)
    assert triggered == []
    sched._maybe_trigger(event, now + dt.timedelta(seconds=10))
    assert triggered == [event]


def test_pending_event_reports_when_it_is_due():
    sched = Scheduler(make_config(), lambda e: None)
    now = dt.datetime.now().astimezone()
    event = make_event(start=now + dt.timedelta(minutes=5))
    assert sched._maybe_trigger(event, now) == event.start - dt.timedelta(seconds=60)


def test_tick_returns_earliest_pending_trigger(monkeypatch):
    from fullscreen_notifications import scheduler as scheduler_mod

    now = dt.datetime.now().astimezone()
    first = make_event(start=now + dt.timedelta(minutes=5), uid="first")
    second = make_event(start=now + dt.timedelta(minutes=30), uid="second")
    ignored = make_event(summary="Focus time", start=now + dt.timedelta(minutes=2), uid="ignored")
    monkeypatch.setattr(scheduler_mod, "fetch_all_events", lambda *_a: [second, ignored, first])

    sched = Scheduler(make_config(ignore_keywords=["focus"]), lambda e: None)
    next_trigger = sched._tick()

    assert next_trigger == first.start - dt.timedelta(seconds=60)


def test_wakes_early_for_a_reminder_due_before_the_next_poll():
    sched = Scheduler(make_config(poll_interval_seconds=60), lambda e: None)
    now = dt.datetime.now().astimezone()
    wait = sched._seconds_until_next_tick(now + dt.timedelta(seconds=20))
    assert 19 < wait <= 20


def test_waits_a_full_poll_interval_when_nothing_is_due_sooner():
    sched = Scheduler(make_config(poll_interval_seconds=60), lambda e: None)
    now = dt.datetime.now().astimezone()
    assert sched._seconds_until_next_tick(None) == 60
    assert sched._seconds_until_next_tick(now + dt.timedelta(hours=1)) == 60
    assert sched._seconds_until_next_tick(now - dt.timedelta(seconds=5)) == 0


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
