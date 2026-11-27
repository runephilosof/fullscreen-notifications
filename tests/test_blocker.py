"""Tests for BlockerWindow's focus-reclaim logic.

These exercise the real GTK window (this suite assumes a display is
available, same as the app itself needs one to run) but avoid depending on
actual window-manager focus behaviour by driving BlockerWindow's own focus
bookkeeping directly instead of waiting on real focus events.
"""

import datetime as dt

import pytest

from fullscreen_notifications.blocker import BlockerWindow, start_time_text
from fullscreen_notifications.eds_source import Event


def make_event():
    now = dt.datetime.now().astimezone()
    return Event(uid="e1", summary="Meeting", start=now, end=None, location="")


def make_window():
    window = BlockerWindow(make_event(), on_dismiss=lambda: None)
    window.realize()
    return window


def test_reclaims_focus_when_no_sibling_has_it(monkeypatch):
    window = make_window()
    presented = []
    monkeypatch.setattr(window, "present", lambda: presented.append(True))
    monkeypatch.setattr(window, "_fullscreen", lambda: None)

    window._reclaim_focus()

    assert presented == [True]


def test_skips_reclaim_when_a_sibling_window_has_focus(monkeypatch):
    """Regression test: on a multi-monitor setup, losing focus to our own
    sibling window (e.g. the copy on another monitor) must not trigger a
    fight to steal focus back -- that fight was making the reminder appear
    to reappear right after being dismissed.
    """
    window_a = make_window()
    window_b = make_window()
    window_a._siblings = [window_b]
    window_b._siblings = [window_a]

    presented = []
    monkeypatch.setattr(window_a, "present", lambda: presented.append(True))
    monkeypatch.setattr(window_a, "_fullscreen", lambda: None)

    # Focus moves from A to B, as happens naturally between our own
    # sibling blocker windows.
    window_a._on_focus_out()
    window_b._has_focus = True

    window_a._reclaim_focus()

    assert presented == []


def test_reclaims_focus_when_focus_leaves_all_our_windows(monkeypatch):
    window_a = make_window()
    window_b = make_window()
    window_a._siblings = [window_b]
    window_b._siblings = [window_a]

    presented = []
    monkeypatch.setattr(window_a, "present", lambda: presented.append(True))
    monkeypatch.setattr(window_a, "_fullscreen", lambda: None)

    # Focus went to some other, unrelated application window, not to a
    # sibling blocker window.
    window_a._on_focus_out()
    window_b._has_focus = False

    window_a._reclaim_focus()

    assert presented == [True]


def test_does_not_reclaim_focus_after_being_dismissed(monkeypatch):
    window = make_window()
    presented = []
    monkeypatch.setattr(window, "present", lambda: presented.append(True))

    window.destroy()
    window._reclaim_focus()

    assert presented == []


def test_start_time_text_for_upcoming_meeting():
    now = dt.datetime(2026, 1, 5, 13, 59).astimezone()
    event = Event(uid="e1", summary="Meeting", start=now + dt.timedelta(minutes=1), end=None)
    assert start_time_text(event, now) == "Starts at 14:00"


def test_start_time_text_for_meeting_already_under_way():
    now = dt.datetime(2026, 1, 5, 14, 3).astimezone()
    event = Event(uid="e1", summary="Meeting", start=now - dt.timedelta(minutes=3), end=None)
    assert start_time_text(event, now) == "Started at 14:00"


def test_start_time_text_shows_local_time_for_event_in_another_timezone():
    now = dt.datetime(2026, 1, 5, 13, 59).astimezone()
    start_utc = (now + dt.timedelta(minutes=1)).astimezone(dt.timezone.utc)
    event = Event(uid="e1", summary="Meeting", start=start_utc, end=None)
    assert start_time_text(event, now) == "Starts at 14:00"
