"""Ties the scheduler (background thread) to the GTK main loop and manages
the lifecycle of the blocker windows (one per monitor).
"""

from __future__ import annotations

import logging
from typing import List

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from .blocker import create_blocker_windows
from .config import Config
from .eds_source import Event
from .scheduler import Scheduler

logger = logging.getLogger(__name__)


class FullscreenNotificationsApp:
    def __init__(self, config: Config):
        self.config = config
        self.scheduler = Scheduler(config, self._queue_show_blocker)
        self._windows: List = []
        self._quit_on_dismiss = False

    def _queue_show_blocker(self, event: Event) -> None:
        logger.debug("Queueing blocker for %r (occurrence=%s)", event.summary, event.occurrence_key())
        GLib.idle_add(self._show_blocker, event)

    def _show_blocker(self, event: Event) -> bool:
        if self._windows:
            # Already showing a reminder; if a second event needs to fire it
            # will be picked up once the current one is dismissed, since the
            # scheduler keeps polling.
            logger.debug(
                "Skipping blocker for %r (occurrence=%s): %d window(s) already showing",
                event.summary,
                event.occurrence_key(),
                len(self._windows),
            )
            return False

        self._windows = create_blocker_windows(event, on_dismiss=self._dismiss)
        logger.debug(
            "Showing %d blocker window(s) for %r (occurrence=%s)",
            len(self._windows),
            event.summary,
            event.occurrence_key(),
        )
        for window in self._windows:
            window.show_all()
        return False

    def _dismiss(self) -> None:
        logger.debug("Dismissing %d blocker window(s)", len(self._windows))
        for window in self._windows:
            window.destroy()
        self._windows = []
        if self._quit_on_dismiss:
            self.stop()

    def show_test_blocker(self, event: Event) -> None:
        self._show_blocker(event)

    def run(self) -> None:
        self.scheduler.start()
        try:
            Gtk.main()
        finally:
            self.scheduler.stop()

    def run_test_blocker(self, event: Event) -> None:
        """Show a single blocker window for testing and exit once it's
        dismissed, without starting the background scheduler.
        """
        self._quit_on_dismiss = True
        GLib.idle_add(self.show_test_blocker, event)
        try:
            Gtk.main()
        finally:
            self.scheduler.stop()

    def stop(self) -> None:
        self.scheduler.stop()
        Gtk.main_quit()
