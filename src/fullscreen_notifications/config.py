"""Configuration loading/saving for Fullscreen Notifications.

Config lives at ``$XDG_CONFIG_HOME/fullscreen-notifications/config.yaml`` (usually
``~/.config/fullscreen-notifications/config.yaml``) and is created with sane defaults the
first time the app runs.
"""

from __future__ import annotations

import dataclasses
import logging
import os
import pathlib
from typing import List

import yaml

logger = logging.getLogger(__name__)

CONFIG_DIR = pathlib.Path(
    os.environ.get("XDG_CONFIG_HOME", str(pathlib.Path.home() / ".config"))
) / "fullscreen-notifications"
CONFIG_FILE = CONFIG_DIR / "config.yaml"

DEFAULT_CONFIG = {
    # Fullscreen Notifications automatically reads every calendar you have enabled on the
    # desktop (GNOME Calendar / GNOME Settings > Online Accounts: Google,
    # Nextcloud/CalDAV, local calendars, webcal/ICS subscriptions, etc).
    # List calendar UIDs here to exclude them (see `fullscreen-notifications calendars list`).
    "excluded_calendar_uids": [],
    # How often to re-check calendars for upcoming events.
    "poll_interval_seconds": 60,
    # How long before a meeting's start time the reminder pops up, in seconds.
    # 0 means exactly at the start time.
    "lead_time_seconds": 60,
    # Skip all-day events (they are rarely "meetings" you can be late for).
    "ignore_all_day_events": True,
    # Case-insensitive substrings; events whose title contains one of these
    # are never blocked (e.g. "Out of office", "Focus time").
    "ignore_keywords": [],
}


@dataclasses.dataclass
class Config:
    excluded_calendar_uids: List[str] = dataclasses.field(default_factory=list)
    poll_interval_seconds: int = 60
    lead_time_seconds: int = 60
    ignore_all_day_events: bool = True
    ignore_keywords: List[str] = dataclasses.field(default_factory=list)


def ensure_default_config() -> pathlib.Path:
    """Create the config directory/file with defaults if missing."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            yaml.safe_dump(DEFAULT_CONFIG, fh, sort_keys=False)
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except OSError:
            pass
    return CONFIG_FILE


def load_config() -> Config:
    ensure_default_config()
    with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    return Config(
        excluded_calendar_uids=[str(u) for u in raw.get("excluded_calendar_uids", []) or []],
        poll_interval_seconds=max(5, int(raw.get("poll_interval_seconds", 60))),
        lead_time_seconds=max(0, int(raw.get("lead_time_seconds", 60))),
        ignore_all_day_events=bool(raw.get("ignore_all_day_events", True)),
        ignore_keywords=[str(k) for k in raw.get("ignore_keywords", []) or []],
    )
