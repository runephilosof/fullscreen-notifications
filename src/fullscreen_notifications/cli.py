"""Command-line entry point for Fullscreen Notifications."""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import subprocess
import sys

from . import config as config_mod
from .app import FullscreenNotificationsApp
from .eds_source import Event

logger = logging.getLogger(__name__)

AUTOSTART_SERVICE = "fullscreen-notifications.service"
DEBUG_ENV_VAR = "FULLSCREEN_NOTIFICATIONS_DEBUG"


def _env_debug_enabled() -> bool:
    return os.environ.get(DEBUG_ENV_VAR, "").strip().lower() in ("1", "true", "yes", "on")


def _handle_config(command: str) -> int:
    if command == "path":
        print(config_mod.CONFIG_FILE)
    elif command == "init":
        path = config_mod.ensure_default_config()
        print(f"Config ready at {path}")
    elif command == "edit":
        path = config_mod.ensure_default_config()
        editor = os.environ.get("EDITOR", "nano")
        subprocess.call([editor, str(path)])
    return 0


def _handle_autostart(command: str) -> int:
    action = "enable" if command == "enable" else "disable"
    try:
        subprocess.run(
            ["systemctl", "--user", action, "--now", AUTOSTART_SERVICE], check=True
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"Failed to {action} autostart: {exc}", file=sys.stderr)
        return 1
    print(f"Autostart {'enabled' if action == 'enable' else 'disabled'}")
    return 0


def _run_test_block() -> int:
    cfg = config_mod.load_config()
    app = FullscreenNotificationsApp(cfg)
    start = dt.datetime.now().astimezone() + dt.timedelta(seconds=cfg.lead_time_seconds)
    fake_event = Event(
        uid="test-event",
        summary="Test meeting (this is a drill)",
        start=start,
        end=start + dt.timedelta(minutes=30),
        location="Nowhere in particular",
    )
    app.run_test_blocker(fake_event)
    return 0


def _list_calendars() -> int:
    from gi.repository import EDataServer

    registry = EDataServer.SourceRegistry.new_sync(None)
    sources = registry.list_sources(EDataServer.SOURCE_EXTENSION_CALENDAR)
    for source in sources:
        enabled = registry.check_enabled(source)
        print(f"{source.get_uid()}\t{'enabled' if enabled else 'disabled'}\t{source.get_display_name()}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fullscreen-notifications",
        description="Fullscreen meeting reminder that makes it impossible to be late.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help=(
            "Enable verbose debug logging (scheduler ticks, blocker focus/dismiss "
            f"events). Can also be enabled via the {DEBUG_ENV_VAR}=1 environment "
            "variable, e.g. for the systemd --user service."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("run", help="Run the meeting-blocker daemon in the foreground")
    sub.add_parser("test-block", help="Immediately show the blocker screen for testing")
    sub.add_parser("calendars", help="List calendars discovered on the desktop, with their UIDs")

    config_parser = sub.add_parser("config", help="Manage configuration")
    config_sub = config_parser.add_subparsers(dest="config_command", required=True)
    config_sub.add_parser("path", help="Print the path to the config file")
    config_sub.add_parser("edit", help="Open the config file in $EDITOR")
    config_sub.add_parser("init", help="Create a default config file if none exists")

    autostart_parser = sub.add_parser("autostart", help="Manage autostart on login")
    autostart_sub = autostart_parser.add_subparsers(dest="autostart_command", required=True)
    autostart_sub.add_parser("enable", help="Start Fullscreen Notifications automatically on login")
    autostart_sub.add_parser("disable", help="Stop starting Fullscreen Notifications automatically")

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    debug = args.debug or _env_debug_enabled()
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if args.command == "run":
        cfg = config_mod.load_config()
        FullscreenNotificationsApp(cfg).run()
        return 0
    if args.command == "test-block":
        return _run_test_block()
    if args.command == "calendars":
        return _list_calendars()
    if args.command == "config":
        return _handle_config(args.config_command)
    if args.command == "autostart":
        return _handle_autostart(args.autostart_command)

    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    sys.exit(main())
