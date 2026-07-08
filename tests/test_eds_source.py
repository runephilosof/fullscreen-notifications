import datetime as dt

import gi

gi.require_version("ICalGLib", "3.0")
from gi.repository import ICalGLib

from fullscreen_notifications.eds_source import (
    Event,
    build_time_range_sexp,
    component_to_event,
    ical_time_to_datetime,
    list_calendar_sources,
)


class FakeIcalTime:
    def __init__(
        self, year, month, day, hour=0, minute=0, second=0, is_date=False, is_utc=False, tzid=None
    ):
        self._year, self._month, self._day = year, month, day
        self._hour, self._minute, self._second = hour, minute, second
        self._is_date, self._is_utc, self._tzid = is_date, is_utc, tzid

    def get_year(self):
        return self._year

    def get_month(self):
        return self._month

    def get_day(self):
        return self._day

    def get_hour(self):
        return self._hour

    def get_minute(self):
        return self._minute

    def get_second(self):
        return self._second

    def is_date(self):
        return self._is_date

    def is_utc(self):
        return self._is_utc

    def get_tzid(self):
        return self._tzid


class FakeComponentDateTime:
    def __init__(self, value, tzid=None):
        self._value = value
        self._tzid = tzid

    def get_value(self):
        return self._value

    def get_tzid(self):
        return self._tzid


class FakeComponentText:
    def __init__(self, value):
        self._value = value

    def get_value(self):
        return self._value


class FakeComponent:
    def __init__(self, uid, summary, dtstart, dtend=None, location="", status=None):
        self._uid = uid
        self._summary = FakeComponentText(summary) if summary is not None else None
        self._dtstart = dtstart
        self._dtend = dtend
        self._location = location
        self._status = status

    def get_uid(self):
        return self._uid

    def get_summary(self):
        return self._summary

    def get_dtstart(self):
        return self._dtstart

    def get_dtend(self):
        return self._dtend

    def get_location(self):
        return self._location

    def get_status(self):
        return self._status


class FakeSource:
    def __init__(self, uid):
        self._uid = uid

    def get_uid(self):
        return self._uid


class FakeRegistry:
    def __init__(self, sources, enabled_uids):
        self._sources = sources
        self._enabled_uids = enabled_uids

    def list_sources(self, extension_name):
        return self._sources

    def check_enabled(self, source):
        return source.get_uid() in self._enabled_uids


def test_ical_time_to_datetime_utc():
    result = ical_time_to_datetime(FakeIcalTime(2026, 7, 7, 14, 30, 0, is_utc=True))
    assert result == dt.datetime(2026, 7, 7, 14, 30, 0, tzinfo=dt.timezone.utc)


def test_ical_time_to_datetime_with_known_tzid():
    result = ical_time_to_datetime(FakeIcalTime(2026, 7, 7, 9, 0, 0, tzid="Europe/Berlin"))
    assert (result.year, result.month, result.day, result.hour, result.minute) == (2026, 7, 7, 9, 0)
    assert result.tzinfo is not None
    assert result.utcoffset() is not None


def test_ical_time_to_datetime_all_day_event():
    result = ical_time_to_datetime(FakeIcalTime(2026, 7, 7, is_date=True))
    assert (result.year, result.month, result.day, result.hour) == (2026, 7, 7, 0)
    assert result.tzinfo is not None


def test_ical_time_to_datetime_unknown_tzid_falls_back_to_local():
    result = ical_time_to_datetime(FakeIcalTime(2026, 7, 7, 10, 0, 0, tzid="Not/ARealZone"))
    assert (result.year, result.hour) == (2026, 10)


def test_build_time_range_sexp_format():
    start = dt.datetime(2026, 7, 7, 0, 0, 0, tzinfo=dt.timezone.utc)
    end = dt.datetime(2026, 7, 8, 0, 0, 0, tzinfo=dt.timezone.utc)
    sexp = build_time_range_sexp(start, end)
    assert sexp == (
        '(occur-in-time-range? (make-time "20260707T000000Z") '
        '(make-time "20260708T000000Z"))'
    )


def test_component_to_event_basic():
    comp = FakeComponent(
        uid="abc123",
        summary="Standup",
        dtstart=FakeComponentDateTime(FakeIcalTime(2026, 7, 7, 10, 0, 0, is_utc=True)),
        dtend=FakeComponentDateTime(FakeIcalTime(2026, 7, 7, 11, 0, 0, is_utc=True)),
        location="Room 1",
    )
    event = component_to_event(comp)
    assert event.uid == "abc123"
    assert event.summary == "Standup"
    assert event.location == "Room 1"
    assert event.start == dt.datetime(2026, 7, 7, 10, 0, 0, tzinfo=dt.timezone.utc)
    assert event.end == dt.datetime(2026, 7, 7, 11, 0, 0, tzinfo=dt.timezone.utc)


def test_component_to_event_cancelled_returns_none():
    comp = FakeComponent(
        uid="x",
        summary="Cancelled thing",
        dtstart=FakeComponentDateTime(FakeIcalTime(2026, 7, 7, 10, 0, 0, is_utc=True)),
        status=ICalGLib.PropertyStatus.CANCELLED,
    )
    assert component_to_event(comp) is None


def test_component_to_event_missing_dtstart_returns_none():
    comp = FakeComponent(uid="x", summary="No start", dtstart=None)
    assert component_to_event(comp) is None


def test_component_to_event_missing_summary_defaults():
    comp = FakeComponent(
        uid="x",
        summary=None,
        dtstart=FakeComponentDateTime(FakeIcalTime(2026, 7, 7, 10, 0, 0, is_utc=True)),
    )
    event = component_to_event(comp)
    assert event.summary == "Untitled event"


def test_event_occurrence_key_unique_per_start():
    e1 = Event(uid="u", summary="s", start=dt.datetime(2026, 7, 7, 10, 0, tzinfo=dt.timezone.utc), end=None)
    e2 = Event(uid="u", summary="s", start=dt.datetime(2026, 7, 14, 10, 0, tzinfo=dt.timezone.utc), end=None)
    assert e1.occurrence_key() != e2.occurrence_key()


def test_list_calendar_sources_filters_disabled_and_excluded():
    sources = [FakeSource("a"), FakeSource("b"), FakeSource("c")]
    registry = FakeRegistry(sources, enabled_uids={"a", "b"})
    result = list_calendar_sources(registry, excluded_uids=["b"])
    assert [s.get_uid() for s in result] == ["a"]
