# Fullscreen Notifications

A fullscreen meeting reminder for Linux desktops. It reads whatever
calendars you already have configured on the desktop (GNOME Calendar /
GNOME Settings > Online Accounts) and, one minute before a meeting starts
(configurable), takes over **every connected screen** with an unmissable modal alert until you
acknowledge it. No more meetings missed because a notification bubble slid
by unnoticed.

## How it works

- A small background daemon (`fullscreen-notifications run`) reads events from every
  calendar enabled on your desktop via Evolution Data Server (EDS) -- the
  same backend GNOME Calendar uses. That means Google, Nextcloud/CalDAV,
  local calendars, and webcal/ICS subscriptions all work automatically,
  with no separate calendar configuration needed.
- One minute before a meeting's start time (see `lead_time_seconds` below),
  a dimmed, modal-style overlay appears on **every monitor**, showing the
  meeting title, time and location. If focus is stolen away, the window
  re-presents itself.
- You acknowledge it with **"I'm heading there now"** or **Esc**. There is
  no snooze -- the goal is to never be late, ever again.

This is a visual/attention takeover, not an input lock: it does not grab
your keyboard or mouse, so you always retain full control of your machine.

## Configuration

Config file: `~/.config/fullscreen-notifications/config.yaml` (created automatically on
first run with defaults).

```yaml
excluded_calendar_uids:    # calendars to skip (see `fullscreen-notifications calendars`)
  - birthdays
poll_interval_seconds: 60  # how often to re-check calendars
lead_time_seconds: 60      # how long before the start time to pop up (0 = at the start)
ignore_all_day_events: true
ignore_keywords:           # skip events whose title contains any of these
  - "Out of office"
  - "Focus time"
```

A config file created by an older version won't contain `lead_time_seconds`;
add the line to change it from the default of 60. Restart the daemon
(`systemctl --user restart fullscreen-notifications.service`) after editing
the config.

Useful commands:

```
fullscreen-notifications calendars          # list calendars discovered on the desktop, with their UIDs
fullscreen-notifications config edit        # open the config file in $EDITOR
fullscreen-notifications config path        # print the config file path
fullscreen-notifications test-block         # preview the blocker immediately with a fake event
fullscreen-notifications autostart enable   # start automatically on login (systemd --user service)
fullscreen-notifications autostart disable
```

## Installing

### From the .deb package

```
./scripts/build-deb.sh
sudo apt install ../fullscreen-notifications_0.1.1-1_all.deb
```

Installing the package registers a `fullscreen-notifications.service` systemd `--user`
unit, enabled globally so it autostarts for every user by default (opt out per-user with
`fullscreen-notifications autostart disable`). Upgrading or reinstalling the package
restarts the running instance for any logged-in user automatically.

To turn on verbose debug logging for the running service (without editing any
files), set the `FULLSCREEN_NOTIFICATIONS_DEBUG` environment variable via a
systemd drop-in:

```
systemctl --user edit fullscreen-notifications.service
```

Add:

```ini
[Service]
Environment=FULLSCREEN_NOTIFICATIONS_DEBUG=1
```

Then restart the service and tail the logs:

```
systemctl --user restart fullscreen-notifications.service
journalctl --user-unit fullscreen-notifications -f
```

Remove the drop-in (`systemctl --user edit fullscreen-notifications.service`,
delete the `Environment=` line) and restart to go back to normal logging.

### From source (for development)

```
pip install -e .
fullscreen-notifications run
```

You'll need the GTK3 and Evolution Data Server introspection bindings
available system-wide (`python3-gi`, `gir1.2-gtk-3.0`,
`gir1.2-edataserver-1.2`, `gir1.2-ecal-2.0` on Debian/Ubuntu), since
PyGObject links against the system libraries.

## Building the .deb

Requires `build-essential devscripts debhelper dh-python python3-all
python3-setuptools` (install with `sudo apt install` if missing):

```
./scripts/build-deb.sh
```

The resulting `.deb` is written to the parent directory.

## Running the tests

```
sudo apt install python3-pytest gir1.2-edataserver-1.2 gir1.2-ecal-2.0
pytest
```

The test suite covers configuration loading, calendar-event parsing
(`ical_time_to_datetime`, `component_to_event`, EDS source filtering), and
the scheduler's trigger logic, using lightweight fakes for the GObject
Introspection types so no real calendar or display is needed.
