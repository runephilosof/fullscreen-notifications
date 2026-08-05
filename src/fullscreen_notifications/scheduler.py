"""Background thread that polls calendars and fires callbacks for events
that are starting right now.
"""

from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import Callable, Set

from .config import Config
from .eds_source import Event, fetch_all_events

logger = logging.getLogger(__name__)

LOOKAHEAD = dt.timedelta(days=2)
LOOKBACK = dt.timedelta(hours=1)
# Forget "already fired" occurrences after this long so the tracking set
# doesn't grow forever.
FIRED_RETENTION = dt.timedelta(days=3)


class Scheduler(threading.Thread):
    """Polls configured calendars and invokes ``on_trigger(event)`` once per
    occurrence, at (or after) its start time.
    """

    def __init__(self, config: Config, on_trigger: Callable[[Event], None]):
        super().__init__(name="fullscreen-notifications-scheduler", daemon=True)
        self.config = config
        self.on_trigger = on_trigger
        self._stop_event = threading.Event()
        self._fired: Set[str] = set()
        self._fired_at: dict = {}

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception:  # noqa: BLE001 - keep the daemon alive no matter what
                logger.exception("Scheduler tick failed")
            self._stop_event.wait(self.config.poll_interval_seconds)

    def _tick(self) -> None:
        now = dt.datetime.now().astimezone()
        window_start = now - LOOKBACK
        window_end = now + LOOKAHEAD

        try:
            events = fetch_all_events(window_start, window_end, self.config.excluded_calendar_uids)
        except Exception:  # noqa: BLE001 - EDS/D-Bus hiccups shouldn't kill the daemon
            logger.exception("Failed to read calendars")
            return

        logger.debug(
            "Tick at %s: fetched %d event(s) in [%s, %s]", now, len(events), window_start, window_end
        )
        for event in events:
            logger.debug(
                "Fetched event %r uid=%s start=%s end=%s",
                event.summary,
                event.uid,
                event.start,
                event.end,
            )
            self._maybe_trigger(event, now)

        self._prune_fired(now)

    def _maybe_trigger(self, event: Event, now: dt.datetime) -> None:
        key = event.occurrence_key()
        if self.config.ignore_all_day_events and event.end and (event.end - event.start) >= dt.timedelta(hours=20):
            logger.debug("Skipping %r (occurrence=%s): all-day event", event.summary, key)
            return
        if any(keyword.lower() in event.summary.lower() for keyword in self.config.ignore_keywords):
            logger.debug("Skipping %r (occurrence=%s): matches ignore keyword", event.summary, key)
            return

        if key in self._fired:
            logger.debug("Skipping %r (occurrence=%s): already fired", event.summary, key)
            return

        if event.start > now:
            return
        # Don't fire for events that are already over (e.g. after the
        # machine woke up from sleep long after the meeting started).
        if event.end is not None and event.end <= now:
            logger.debug("Skipping %r (occurrence=%s): already ended", event.summary, key)
            return

        self._fired.add(key)
        self._fired_at[key] = now
        logger.info("Triggering block for %r starting %s (occurrence=%s)", event.summary, event.start, key)
        self.on_trigger(event)

    def _prune_fired(self, now: dt.datetime) -> None:
        stale = [key for key, fired_at in self._fired_at.items() if now - fired_at > FIRED_RETENTION]
        for key in stale:
            self._fired.discard(key)
            self._fired_at.pop(key, None)
        if stale:
            logger.debug("Pruned %d stale fired occurrence(s)", len(stale))
