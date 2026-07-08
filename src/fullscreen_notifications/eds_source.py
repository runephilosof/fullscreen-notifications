"""Reads calendar events from the calendars configured on the desktop
(GNOME Calendar / GNOME Online Accounts), via Evolution Data Server (EDS).

This means any calendar visible in GNOME Calendar or GNOME Settings ->
Online Accounts (Google, Nextcloud/CalDAV, a local calendar, a webcal/ICS
subscription, etc.) is automatically picked up -- no separate
configuration of calendar URLs is needed.
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from typing import Iterable, List, Optional
from zoneinfo import ZoneInfo

import gi

gi.require_version("EDataServer", "1.2")
gi.require_version("ECal", "2.0")
gi.require_version("ICalGLib", "3.0")
from gi.repository import ECal, EDataServer, GLib, ICalGLib  # noqa: E402

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 5


@dataclass
class Event:
    uid: str
    summary: str
    start: dt.datetime
    end: Optional[dt.datetime]
    location: str = ""

    def occurrence_key(self) -> str:
        """A key unique to this specific occurrence of a (possibly recurring) event."""
        return f"{self.uid}|{self.start.isoformat()}"


def ical_time_to_datetime(ical_time, tzid_override: Optional[str] = None) -> dt.datetime:
    """Convert an ICalGLib.Time (or any object with the same read-only
    accessor methods) into an aware Python datetime.

    Accepting a duck-typed object rather than requiring a real
    ``ICalGLib.Time`` makes this straightforward to unit test with
    lightweight fakes.
    """
    year, month, day = ical_time.get_year(), ical_time.get_month(), ical_time.get_day()

    if ical_time.is_date():
        naive = dt.datetime(year, month, day)
        return naive.astimezone()

    hour, minute, second = ical_time.get_hour(), ical_time.get_minute(), ical_time.get_second()
    naive = dt.datetime(year, month, day, hour, minute, second)

    if ical_time.is_utc():
        return naive.replace(tzinfo=dt.timezone.utc)

    tzid = tzid_override or ical_time.get_tzid()
    if tzid:
        try:
            return naive.replace(tzinfo=ZoneInfo(tzid))
        except Exception:  # noqa: BLE001 - unknown/invalid tzid, fall back below
            logger.debug("Unknown timezone id %r, treating as local time", tzid)

    # Floating time with no resolvable timezone: assume local time.
    return naive.astimezone()


def _extract_datetime(component_datetime) -> Optional[dt.datetime]:
    if component_datetime is None:
        return None
    value = component_datetime.get_value()
    if value is None:
        return None
    return ical_time_to_datetime(value, tzid_override=component_datetime.get_tzid())


def build_time_range_sexp(window_start: dt.datetime, window_end: dt.datetime) -> str:
    """Build an EDS S-expression query matching events overlapping the window."""

    def fmt(value: dt.datetime) -> str:
        return value.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    return f'(occur-in-time-range? (make-time "{fmt(window_start)}") (make-time "{fmt(window_end)}"))'


def component_to_event(component) -> Optional[Event]:
    """Convert an ECal.Component (or a duck-typed fake) into an Event.

    Returns None for cancelled components or components without a start time.
    """
    status = component.get_status()
    if status == ICalGLib.PropertyStatus.CANCELLED:
        return None

    dtstart = _extract_datetime(component.get_dtstart())
    if dtstart is None:
        return None
    dtend = _extract_datetime(component.get_dtend())

    summary_text = component.get_summary()
    summary = summary_text.get_value() if summary_text is not None else "Untitled event"

    location = component.get_location() or ""
    uid = component.get_uid()

    return Event(uid=uid, summary=summary, start=dtstart, end=dtend, location=location)


def list_calendar_sources(
    registry: "EDataServer.SourceRegistry", excluded_uids: Iterable[str] = ()
) -> List["EDataServer.Source"]:
    """Return enabled calendar sources, skipping any UID in ``excluded_uids``."""
    excluded = set(excluded_uids)
    sources = registry.list_sources(EDataServer.SOURCE_EXTENSION_CALENDAR)
    return [s for s in sources if registry.check_enabled(s) and s.get_uid() not in excluded]


def fetch_events_for_source(
    source: "EDataServer.Source", window_start: dt.datetime, window_end: dt.datetime
) -> List[Event]:
    """Connect to a single calendar source and return events in the window."""
    client = ECal.Client.connect_sync(
        source, ECal.ClientSourceType.EVENTS, CONNECT_TIMEOUT_SECONDS, None
    )
    sexp = build_time_range_sexp(window_start, window_end)
    success, comps = client.get_object_list_as_comps_sync(sexp, None)
    if not success:
        return []

    events = []
    for comp in comps:
        event = component_to_event(comp)
        if event is not None:
            events.append(event)
    return events


def fetch_all_events(
    window_start: dt.datetime,
    window_end: dt.datetime,
    excluded_calendar_uids: Iterable[str] = (),
) -> List[Event]:
    """Fetch events from every enabled desktop calendar in the given window."""
    registry = EDataServer.SourceRegistry.new_sync(None)
    events: List[Event] = []
    for source in list_calendar_sources(registry, excluded_calendar_uids):
        try:
            events.extend(fetch_events_for_source(source, window_start, window_end))
        except GLib.Error as exc:
            logger.warning("Failed to read calendar %r: %s", source.get_display_name(), exc)
    return events
