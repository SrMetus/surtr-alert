# Surtr Alert

Surtr Alert is a lightweight notification plugin for WeeChat on Linux.

It monitors relevant IRC activity and sends desktop notifications so you can keep using WeeChat without having to watch the terminal constantly.

## Features

- Channel mention detection
- Private message notifications
- IRC notice notifications
- Friend join and quit alerts
- Configurable monitored channels
- Configurable ignored nicks
- Desktop notifications with `notify-send`
- Terminal, Zenity, and local log fallbacks
- Optional notification sounds
- Asynchronous X11 window focus suppression
- Per-server, sender and event notification cooldown
- Custom sound file support
- Native WeeChat plugin configuration
- Debug mode for troubleshooting

## Requirements

- Linux
- WeeChat with Python scripting support
- Python 3
- `notify-send` for desktop notifications

Optional sound support can use tools such as:

- `ffplay`
- `paplay`
- `aplay`
- `canberra-gtk-play`

## Installation

Copy `surtr_alert.py` into your WeeChat Python scripts directory.

A common location is:

```text
~/.local/share/weechat/python/
```

To load it manually from WeeChat:

```text
/python load surtr_alert.py
```

To load it automatically when WeeChat starts, place the script in:

```text
~/.local/share/weechat/python/autoload/
```

## Usage

Run:

```text
/alert
```

to display the current configuration and status.

### Main commands

```text
/alert on
/alert off

/alert debug on
/alert debug off

/alert method notify-send
/alert method terminal
/alert method zenity
/alert method log

/alert sound on
/alert sound off

/alert soundfile /path/to/sound.mp3
/alert soundfile clear

/alert amigo add <nick>
/alert amigo del <nick>

/alert ignore add <nick>
/alert ignore del <nick>

/alert channel add <channel>
/alert channel del <channel>
/alert channel clear

/alert test
```

## Notification types

Surtr Alert can notify you when:

- your nick is mentioned in a channel;
- you receive a private message;
- you receive an IRC notice;
- a configured friend joins IRC;
- a configured friend disconnects.

Each notification type can be enabled or disabled through WeeChat's plugin configuration.

## Configuration

Settings are stored using WeeChat's native plugin configuration system under:

```text
plugins.var.python.surtr_alert.*
```

Examples:

```text
/set plugins.var.python.surtr_alert.notify.mention on
/set plugins.var.python.surtr_alert.notify.pv on
/set plugins.var.python.surtr_alert.sound.enabled on
/set plugins.var.python.surtr_alert.method.primary notify-send
```

This keeps the plugin self-contained and avoids additional configuration files.

### Notification delivery and expiration

`notification.timeout` defaults to `5000` milliseconds. Set it with:

```text
/set plugins.var.python.surtr_alert.notification.timeout 5000
```

Values must be decimal integers from 1 through 86400000 milliseconds. Invalid
values use 5000 milliseconds without overwriting the stored setting. Existing
configuration keys remain supported; missing defaults are added on script load.
Private messages and mentions now use normal urgency, including `@nick` mentions.

`notify-send` receives the duration in milliseconds; the desktop notification
server ultimately controls whether it honors expiration. Zenity rounds the
duration up to whole seconds. Closing a Zenity dialog or its normal expiration
does not trigger the fallback.

External commands run asynchronously through WeeChat's process hooks with
separate arguments and no shell. Each failed delivery attempts the distinct
configured fallback once. Sound runs once after delivery completes or all
methods fail. Process startup errors, nonzero failure codes and process timeouts
are handled without logging private process output. Notification commands have
a 2-second execution limit; Zenity gets its display duration plus 2 seconds.
Audio processes have a 30-second limit. The log method writes to the existing
`~/.weechat/logs/surtr_alert.log` path in a WeeChat-managed child process.

Executable paths, including missing programs, are cached until script reload.
Reload the script after installing or moving notification/audio programs or
changing `PATH`.

### Window focus and anti-spam

New settings are added on load without changing existing configuration:

| Setting | Default | Accepted values |
| --- | --- | --- |
| `focus.suppress` | `on` | `on`, `off` |
| `focus.window_title` | `weechat` | Exact, case-sensitive window title |
| `antispam.enabled` | `on` | `on`, `off` |
| `antispam.cooldown` | `5` | Integer seconds, 1 through 86400 |

```text
/set plugins.var.python.surtr_alert.focus.suppress on
/set plugins.var.python.surtr_alert.focus.window_title weechat
/set plugins.var.python.surtr_alert.antispam.enabled on
/set plugins.var.python.surtr_alert.antispam.cooldown 5
```

Focus detection optionally uses `xprop` and an X11 window manager supporting
`_NET_ACTIVE_WINDOW`. It reads the active window's `_NET_WM_NAME`, falling back
to `WM_NAME`, and compares the complete title. It does not depend on a terminal
class, a fixed PID, a fixed window ID, or the current WeeChat buffer. In the
target XFCE/X11 setup, Kitty's title must remain `weechat`; another Kitty window
with a different title does not suppress notifications. Configure another title
if needed. Invalid booleans use `on`; invalid cooldowns use 5 seconds. Empty,
whitespace-only, control-containing or over-1024-character titles use `weechat`.
Stored settings are never overwritten by validation.

Events waiting for focus detection share one asynchronous query sequence.
Each `xprop` process has a 500 ms timeout. A matching title is followed by a
second active-window lookup to reject a changed snapshot. Focus results are
not cached between batches. A focused matching window suppresses the entire
event, including desktop delivery, fallbacks and sound. A minimized or
background WeeChat window permits delivery. Focus-suppressed events do not
start the cooldown.

Missing `xprop`, missing `DISPLAY`, non-X11 sessions (including Wayland), process
errors, timeouts and unrecognized results permit notifications. Reload after
installing `xprop`, since executable lookup caches missing programs too.
Native Wayland detection is not supported. Titles are an identification hint:
another window with the exact same title is indistinguishable, and terminal
title changes or multiplexers can prevent a match. Use a unique, stable title.
Focus is a snapshot before delivery; changes after the query or while a desktop
notification or sound is already being delivered cannot retract it. A changed
window during confirmation is treated as unknown and permits delivery.

Anti-spam uses a monotonic clock and independent keys for server, sender
(case-insensitive) and event type (`mention`, `pv`, `notice`, `join`, `quit`).
Channels share the sender/event cooldown within a server. The cooldown is
reserved immediately before asynchronous delivery, so concurrent events cannot
send duplicate notifications while a delivery callback is pending. Suppressed
events play no sound and do not extend the interval. Failed delivery attempts
still consume the cooldown. Disabling anti-spam permits every eligible event
and clears its cache when the next event reaches delivery.

Expired cooldown entries are removed on eligible events. Both the cooldown
cache and pending focus queue are limited to 1024 entries. At capacity, the
oldest cooldown entry is evicted; overflowing focus events proceed with unknown
focus and still apply anti-spam. These bounds can allow additional notifications
under extreme load. Reloading the script clears in-memory state.

`/alert test` always bypasses focus and cooldown, without modifying their state.
It still honors the configured delivery methods, duration and sound settings.

## Custom sounds

To use a custom notification sound:

```text
/alert soundfile /path/to/notification.mp3
```

To return to automatic sound detection:

```text
/alert soundfile clear
```

Surtr Alert can automatically detect supported Linux audio tools when no custom sound is configured.

`sound.cmd` still accepts an executable and quoted arguments, for example
`paplay "/path/with spaces/sound.oga"`. It takes precedence over `sound.file`.
Shell substitutions, pipelines, redirections and environment assignments are
no longer interpreted; direct shell commands such as `sh -c` are rejected.
Existing commands that relied on shell syntax must be changed to a direct audio
executable invocation. Custom sound file paths continue to support `~` expansion.

### Delivery regression tests

Maintainers can run only the delivery tests and the affected IRC regressions:

```bash
uv run --with pytest python -m pytest -q tests/test_smart_notifications.py tests/test_notification_delivery.py tests/test_irc_events.py
```

The process mocks follow the
[WeeChat 4.10.5 process API](https://weechat.org/files/doc/weechat/stable/weechat_plugin_api.en.html#_hook_process_hashtable):
hook creation returns a pointer string (empty on failure), callbacks can report
`WEECHAT_HOOK_PROCESS_RUNNING` before a final result, and `func:` workers return
strings through callback output. Desktop/audio integration still requires a
real WeeChat session.

## Design

Surtr Alert is intentionally small and event-driven.

```text
IRC event
    ↓
WeeChat signal hook
    ↓
Filtering / mention detection
    ↓
Notification handling
    ↓
Desktop · terminal · log · sound
```

The plugin uses WeeChat signal hooks to react to IRC events and standard Linux utilities to deliver notifications.

No external web service is required.

## Development

Maintainers run validations using uv. Agents must not execute tests, linters,
compilation or syntax checks. To run the focused smart notification tests:

```bash
uv run --with pytest python -m pytest -q tests/test_smart_notifications.py
```

Because the script depends on WeeChat's Python API, full behavior should be tested inside WeeChat.

## License

MIT License. See [LICENSE](LICENSE).
