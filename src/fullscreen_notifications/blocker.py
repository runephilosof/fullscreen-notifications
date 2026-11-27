"""The unmissable fullscreen blocker window(s).

One borderless window is created per connected monitor so the reminder
covers every screen in a multi-monitor setup. Each window dims the
background and shows a centered modal card with the meeting details.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Callable, List, Optional

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .eds_source import Event  # noqa: E402

logger = logging.getLogger(__name__)


def _pango_attrs(scale: float = 1.0, bold: bool = False) -> Pango.AttrList:
    attrs = Pango.AttrList()
    attrs.insert(Pango.attr_scale_new(scale))
    if bold:
        attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
    return attrs


def start_time_text(event: Event, now: Optional[dt.datetime] = None) -> str:
    """ "Starts at 14:00" / "Started at 14:00", in local time. The reminder
    normally pops up shortly before the meeting, but can also appear after
    it has begun (e.g. the machine just woke from sleep).
    """
    now = now or dt.datetime.now().astimezone()
    verb = "Starts" if event.start > now else "Started"
    return f"{verb} at {event.start.astimezone():%H:%M}"


_CSS = b"""
window.fsn-blocker {
    background-color: rgba(0, 0, 0, 0.55);
}
window.fsn-blocker.no-compositing {
    background-color: rgba(20, 20, 20, 0.96);
}
.fsn-card {
    background-color: #232323;
    border-radius: 18px;
    padding: 48px 64px;
}
.fsn-title {
    color: #ffffff;
}
.fsn-subtitle {
    color: #d6d6d6;
}
.fsn-hint {
    color: #9a9a9a;
}
"""


def _install_css() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(_CSS)
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )


_install_css()


class BlockerWindow(Gtk.Window):
    """A borderless, always-on-top, fullscreen modal-style overlay that keeps
    re-taking focus until the user explicitly acknowledges the meeting.
    """

    def __init__(
        self,
        event: Event,
        on_dismiss: Callable[[], None],
        monitor_index: Optional[int] = None,
    ):
        super().__init__(title="Meeting time")
        self._on_dismiss = on_dismiss
        self._monitor_index = monitor_index
        self._siblings: List["BlockerWindow"] = []
        self._has_focus = False

        style_context = self.get_style_context()
        style_context.add_class("fsn-blocker")
        screen = Gdk.Screen.get_default()
        if screen is not None:
            visual = screen.get_rgba_visual()
            if visual is not None and screen.is_composited():
                self.set_visual(visual)
            else:
                style_context.add_class("no-compositing")

        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        self.stick()

        self.connect("delete-event", self._on_delete_event)
        self.connect("focus-in-event", self._on_focus_in)
        self.connect("focus-out-event", self._on_focus_out)
        self.connect("key-press-event", self._on_key_press)
        self.connect("realize", lambda *_a: self._fullscreen())

        outer = Gtk.Box()
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_halign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        card.get_style_context().add_class("fsn-card")

        title = Gtk.Label(label=f"Time for: {event.summary}")
        title.get_style_context().add_class("fsn-title")
        title.set_line_wrap(True)
        title.set_justify(Gtk.Justification.CENTER)
        title.set_attributes(_pango_attrs(scale=2.2, bold=True))
        card.pack_start(title, False, False, 0)

        subtitle_text = start_time_text(event)
        if event.location:
            subtitle_text += f"  \u2022  {event.location}"
        subtitle = Gtk.Label(label=subtitle_text)
        subtitle.get_style_context().add_class("fsn-subtitle")
        subtitle.set_attributes(_pango_attrs(scale=1.3))
        card.pack_start(subtitle, False, False, 0)

        dismiss_btn = Gtk.Button(label="I'm heading there now")
        dismiss_btn.set_halign(Gtk.Align.CENTER)
        dismiss_btn.get_style_context().add_class("suggested-action")
        dismiss_btn.connect("clicked", lambda *_a: self._on_dismiss())
        card.pack_start(dismiss_btn, False, False, 0)

        hint = Gtk.Label(label="Press Esc to dismiss")
        hint.get_style_context().add_class("fsn-hint")
        card.pack_start(hint, False, False, 0)

        outer.pack_start(card, False, False, 0)
        self.add(outer)

    def _fullscreen(self) -> None:
        screen = self.get_screen()
        if self._monitor_index is not None and screen is not None:
            self.fullscreen_on_monitor(screen, self._monitor_index)
        else:
            self.fullscreen()

    def _on_delete_event(self, *_args) -> bool:
        # Refuse to be closed via a window manager close action; the user
        # must use the on-screen button (or Esc).
        return True

    def _on_focus_in(self, *_args) -> bool:
        logger.debug("Window (monitor=%s) gained focus", self._monitor_index)
        self._has_focus = True
        return False

    def _on_focus_out(self, *_args) -> bool:
        # If the window manager lets focus slip away, reclaim it shortly
        # after so the reminder can't just be alt-tabbed into the background.
        logger.debug("Window (monitor=%s) lost focus", self._monitor_index)
        self._has_focus = False
        GLib.timeout_add(200, self._reclaim_focus)
        return False

    def _reclaim_focus(self) -> bool:
        if not self.get_realized():
            logger.debug("Window (monitor=%s) reclaim skipped: not realized (destroyed?)", self._monitor_index)
            return False
        if any(sibling._has_focus for sibling in self._siblings):
            # Focus just moved to one of our own blocker windows (e.g. the
            # copy on another monitor) -- don't fight it for focus, or the
            # windows end up stealing it back and forth from each other.
            # We track this ourselves rather than via Gtk.Window.is_active(),
            # which many window managers don't update reliably for
            # undecorated, skip-taskbar windows like these.
            logger.debug("Window (monitor=%s) reclaim skipped: a sibling window has focus", self._monitor_index)
            return False
        logger.debug("Window (monitor=%s) reclaiming focus", self._monitor_index)
        self.present()
        self._fullscreen()
        return False

    def _on_key_press(self, _widget, key_event) -> bool:
        if key_event.keyval == Gdk.KEY_Escape:
            self._on_dismiss()
            return True
        return False


def create_blocker_windows(event: Event, on_dismiss: Callable[[], None]) -> List[BlockerWindow]:
    """Create one fullscreen blocker window per connected monitor."""
    display = Gdk.Display.get_default()
    if display is None:
        logger.debug("No Gdk display available; creating a single, non-monitor-targeted window")
        return [BlockerWindow(event, on_dismiss=on_dismiss)]

    n_monitors = display.get_n_monitors()
    logger.debug("Detected %d monitor(s)", n_monitors)
    if n_monitors <= 1:
        return [BlockerWindow(event, on_dismiss=on_dismiss)]

    windows = [
        BlockerWindow(event, on_dismiss=on_dismiss, monitor_index=i) for i in range(n_monitors)
    ]
    for window in windows:
        window._siblings = [w for w in windows if w is not window]
    return windows
