# Surtr Alert

[![CI](https://github.com/SrMetus/surtr-alert/actions/workflows/ci.yml/badge.svg)](https://github.com/SrMetus/surtr-alert/actions/workflows/ci.yml)

Surtr Alert is a lightweight notification plugin for WeeChat on Linux.

It monitors relevant IRC activity and sends desktop notifications so you can keep using WeeChat without having to watch the terminal constantly.

## Features

- Channel mention detection
- Private message notifications
- IRC notice notifications
- Per-server friend online/offline alerts with MONITOR and ISON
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
- Targeted minimums: WeeChat 4.1.1 and Python 3.9 (not validated minimums)
- Optional `notify-send` plus a working notification service for desktop delivery

Optional sound support can use tools such as:

- `ffplay`
- `paplay`
- `aplay`
- `canberra-gtk-play`

## Verified environment

The maintainer reports **350 automated tests passed in 0.99 seconds**.
On **CachyOS with XFCE/X11, WeeChat 4.10.5, Python 3.14.10 and Kitty**, desktop
notifications, sound, X11 focus suppression and `/alert doctor` are working.
The startup banner also includes `/alert doctor`.

These results do not verify WSL, Wayland, headless sessions or other
distributions. Confirmed package availability is separate from integration
testing.

## Automated testing and continuous integration

With [uv installed](https://docs.astral.sh/uv/getting-started/installation/),
run the complete test suite from the repository root:

```bash
uv run --isolated --no-project --python 3.14 --with pytest==8.4.2 python -m pytest -q tests
```

uv selects the requested Python version (downloading it if necessary) and
manages pytest in an isolated environment. No project installation is needed.
pytest is a test-only dependency; the plugin still has no third-party runtime
Python dependencies. CI and this command use pytest 8.4.2 so every matrix entry
uses the same pytest release with Python 3.9 support.

The [CI workflow](.github/workflows/ci.yml) runs on pushes to `main`, pull
requests targeting `main`, and manual `workflow_dispatch` runs. Each Ubuntu job
runs all tests on one of Python **3.9, 3.10, 3.11, 3.12, 3.13 and 3.14**, using
an available patch release for that minor version. Jobs have a ten-minute
timeout. A test failure fails its job; matrix fail-fast is disabled so the
other Python versions can finish independently.

To exercise the same matrix locally, stopping with a nonzero exit status if
any version fails:

```bash
for version in 3.9 3.10 3.11 3.12 3.13 3.14; do
    uv run --isolated --no-project --python "$version" --with pytest==8.4.2 python -m pytest -q tests || exit "$?"
done
```

The tests mock WeeChat and external process hooks. They require no WeeChat
installation, graphical session, audio service or external IRC connection.
They exercise Python behavior and simulated API interactions, not real desktop
delivery, sound, focus detection or live IRC behavior. Those still require
[manual integration testing](docs/troubleshooting.md) in the target environment.

Source review found no apparent syntax or standard-library incompatibilities
across Python 3.9–3.14. In particular, `str.removeprefix` in the plugin and test
fixtures requires Python 3.9, consistent with the targeted minimum. This review
does not establish passing matrix results: those remain pending actual GitHub
Actions runs. The maintainer's local results above are separate evidence.

## Environment diagnostics and compatibility

Use `/alert doctor` for distribution, WSL/WSLg and display hints, WeeChat/Python
versions, notification executables/service ownership, audio players/service
and focus capability. Available, Missing, Unsupported and Unverified describe
specific evidence; installed executables and display variables do not prove
working backends. Service probes are asynchronous and bounded. Existing methods
and custom sounds are preserved; no Windows backend is introduced.

See [installation by distribution](docs/installation.md),
[compatibility and tested versus unverified environments](docs/compatibility.md),
and [troubleshooting and manual validation](docs/troubleshooting.md).
Wayland/Windows Terminal focus is unsupported and fails open. Working Linux
graphical delivery under WSL remains available; headless sessions can use
terminal/log. Missing default sound files no longer trigger nonexistent paths
or ALSA noise playback; configure a readable sound file if needed.

## Installation

Follow the [installation guide](docs/installation.md) for copy-paste package
commands, separated into required and optional dependencies, then script
installation, autoload and updates. It covers custom WeeChat data directories.

After copying the script into your WeeChat data directory's `python/` folder,
run these commands inside WeeChat:

```text
/python load surtr_alert.py
/alert doctor
```

## Usage

Run:

```text
/alert
```

to display a branded SURTR ALERT header with the current version and a compact
summary in four sections: SERVER, NOTIFICATIONS, DELIVERY
and SMART SETTINGS. The server section shows the network, nickname and number
of tracked friends. Outside an IRC server context, status says so and omits the nickname.
DND expiration is displayed in local date/time with its timezone.
Use `/alert help` or WeeChat's `/help alert` for the same command reference.

The interface uses English throughout, with native WeeChat foreground colors:
green for enabled/online, red for disabled/offline or errors, and yellow for
warnings/unknown states. Emoji section icons, bold headings and bounded label padding keep the output
readable in narrow buffers. Long nicknames put their state on the next line;
long filenames and other values wrap naturally in WeeChat. Colors reset after each
formatted value and use the terminal palette without overriding its background.

`/alert config` uses a SURTR ALERT header and six compact groups: Notifications,
Delivery, Sound, Filters, Smart Settings and Friends (presence settings). Descriptive labels show
notification switches, delivery methods, sound filenames, ignored nicknames,
monitored channels, focus settings, DND, privacy and debug status. Sound paths
are shortened to filenames; a custom player command is identified without
printing its arguments. Empty sound settings display Automatic or Default;
empty channel filters display All channels. Durations use hours, minutes,
seconds and milliseconds as needed. DND expiration uses local date/time.

Settings are global except for the explicitly labeled server presence method,
polling interval and friend count. Inherited presence values are marked
(global). Outside IRC, global settings remain visible with a prompt to select
an IRC buffer. Both status views show effective settings; Debug reflects the
running mode set by `/alert debug` or at load. Unknown plugin keys and unrelated
WeeChat options are not displayed.

Full paths, command arguments and raw values remain available through native
WeeChat configuration:

```text
/set plugins.var.python.surtr_alert.*
/set plugins.var.python.surtr_alert.sound.file
/set plugins.var.python.surtr_alert.presence.method.<server>
```

`/alert friend` is the only friend management command, supporting add, del, list
and status with optional `-server` selection. Existing friend configuration data
is unchanged. List and status show a server heading, each nickname's observed state,
and total/online/offline/unknown counts. Every nickname has a colored `●`:
green for Online, red for Offline, and yellow for Unknown. Nicknames use the
normal foreground; status labels use their corresponding state color.
Empty lists have an explicit message.
Neither command sends a presence query; displayed states are the last recorded
observations and remain unknown until observed.

Both help entry points share the branded header and group commands into
Commands, Notifications, Friends,
Sound, Filters, Privacy (including DND), and Debugging, with configuration examples.

Startup shows the actual script version, a successful-load confirmation, the
detected audio player (or None detected), `/alert help`, and then
`🩺 Diagnostics: /alert doctor`. Branded headers
use compact 30-column separators in WeeChat's native cyan. Notification titles
and command confirmations include meaningful icons; desktop titles contain no
WeeChat color codes. Emoji appearance and width depend on the terminal font.

### Main commands

```text
/alert config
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

/alert friend add <nick>
/alert friend del <nick>
/alert friend list
/alert friend status
/alert friend add <nick> -server <server>

/alert ignore add <nick>
/alert ignore del <nick>
/alert ignore list

/alert channel add <channel>
/alert channel del <channel>
/alert channel clear
/alert channel list

/alert dnd on|off|<minutes>|status
/alert privacy on|off|status
/alert help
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

### Per-server friend presence

Friend presence follows nicknames on each IRC server, without requiring shared
channels. JOIN and PART never generate friend notifications. `notify.join`
now controls known offline → online transitions; `notify.quit` controls known
online → offline transitions. Their existing values are preserved. The first
observation is silent, including after loading, reconnecting, changing the
presence method or CASEMAPPING, and adding a friend. Status is `unknown` until
observed, then `online` or `offline`. Suppression by focus, cooldown or notification
settings never prevents the presence state from being updated.

| Setting | Default | Meaning |
| --- | --- | --- |
| `friends.list` | not created | Inactive legacy data retained for manual migration |
| `friends.list.<server>` | unset (empty list) | Independent comma-separated list for this server only |
| `presence.method` | `auto` | `auto`, `monitor`, or `ison` |
| `presence.method.<server>` | unset | Override the global method |
| `presence.poll_interval` | `30` | ISON polling interval in seconds, integer 1–86400 |
| `presence.poll_interval.<server>` | unset | Override the global interval |

`auto` uses MONITOR only when advertised in ISUPPORT and falls back to ISON.
`ison` bypasses MONITOR completely: use this on networks with unreliable MONITOR.
`monitor` requires advertised MONITOR support; without it friends remain unknown.
Both MONITOR modes also use ISON snapshots to establish and reconcile state,
confirm offline reports, and cover friends beyond the shared MONITOR limit.
Recognition of `MONITOR L` alone is not considered proof of support or correctness.
A full or failed MONITOR list switches tracking to ISON for that connection.
Invalid methods and intervals use `auto` and 30 seconds without rewriting settings.

```text
/alert friend add Friend
/alert friend del Friend
/alert friend list
/alert friend status
/alert friend add Friend -server NetChat
/alert friend del Friend -server NetChat
/alert friend list -server NetChat
/alert friend status -server NetChat

/set plugins.var.python.surtr_alert.friends.list.NetChat Friend,OtherFriend
/set plugins.var.python.surtr_alert.presence.method auto
/set plugins.var.python.surtr_alert.presence.poll_interval 30
/set plugins.var.python.surtr_alert.presence.method.NetChat ison
/set plugins.var.python.surtr_alert.presence.method.ChatLatinos ison
/set plugins.var.python.surtr_alert.presence.method.ChatZona ison
/set plugins.var.python.surtr_alert.presence.poll_interval.NetChat 30
/set plugins.var.python.surtr_alert.notify.join on
/set plugins.var.python.surtr_alert.notify.quit on
```

Use the exact internal WeeChat server name. Commands default to the current
buffer's server. From a buffer without an IRC server, `-server <server>` is
required for add, del, list and status. Explicit server names must exist in WeeChat and contain only ASCII letters,
digits, dots, underscores or hyphens (up to 128 characters). Friend names use
conservative IRC ASCII nickname syntax (up to 64 characters), also checked with
WeeChat's native nickname validator. Server CASEMAPPING supports `ascii`,
`strict-rfc1459` and `rfc1459` (the default if not advertised).

Friend lists never inherit `friends.list`. An unconfigured server starts empty;
adding or removing a friend changes only `friends.list.<server>`. Removing that
option with `/unset` also leaves the server with an empty list. Existing
server-specific lists are preserved, including explicitly empty lists.
Configuration changes are picked up on the next timer tick.

#### Legacy configuration migration

Non-empty `friends.list` values remain stored but inactive. Startup prints a
migration reminder; the plugin never assigns these friends to any server.
To migrate manually:

1. Inspect `/set plugins.var.python.surtr_alert.friends.list` and the existing
   `/alert friend list -server <server>` for each intended server.
2. Add each intended friend with `/alert friend add <nick> -server <server>`.
   This preserves other friends already configured for that server. Alternatively,
   set `plugins.var.python.surtr_alert.friends.list.<server>` to a comma-separated
   list, taking care to include existing friends because `/set` replaces the list.
3. Verify `/alert friend list -server <server>` for every intended server. Only
   then, if desired, manually `/unset plugins.var.python.surtr_alert.friends.list`.

Initialization migrates valid legacy `notify.private` values (`on` or `off`) to
`notify.pv` only when the latter option is absent, before installing defaults.
An explicitly configured `notify.pv`, even empty, is never overwritten. Once the
destination exists, the valid obsolete `notify.private` option is removed.
Unrecognized legacy values remain stored for manual review; if `notify.pv` is
missing it receives its normal `on` default.

Cleanup removes only these exact obsolete keyword options: `notify.keyword`,
`keywords.list`, and `sound.keyword`. Keyword notifications are unsupported.
Other unknown options are preserved, including unknown keyword-related names;
there is no wildcard deletion. Repeating initialization does not change migrated
settings. All current notification, sound, presence, focus, anti-spam, DND and
privacy settings are preserved. Normal WeeChat configuration saving applies.

Presence uses the documented
[WeeChat 4.10.5 IRC signals and command redirection API](https://weechat.org/files/doc/weechat/stable/weechat_plugin_api.en.html#_hsignal_irc_redirect_command).
Numeric 303 is accepted only through the plugin's own ISON redirection. MONITOR
732 lists are collected until 733; neither establishes online/offline status.
730 accepts grouped nicknames or hostmasks (only the nickname is used). 731
requests ISON verification; 734 never implies disconnection. QUIT supplements
presence, with duplicate suppression and protection against older poll results.
NICK updates the old and new configured nicknames independently; friends do not
follow accounts, people, or hostmasks across nick changes.

ISON batches reserve space for reply prefixes within the IRC 512-byte line limit.
Only one query per server is outstanding, with batches paced by the one-second
timer. Large lists, server throttling and low-priority send queues can increase
detection latency beyond the configured polling interval. Empty complete 303
responses mean offline; errors, malformed/incomplete responses and timeouts do
not. Status after a failure is the last known observation, not a live guarantee.
A failed/ambiguous ISON transaction pauses ISON until reconnection, with a local
status message, to avoid treating a late unlabelled response as a new snapshot.
Syntactically complete but dishonest server replies cannot be detected reliably.

MONITOR's list is shared by the entire connection. Surtr Alert reads it before
adding missing names, respects advertised capacity, and never sends `MONITOR C`
or `MONITOR -`. Removing a friend or unloading the script therefore leaves its
MONITOR entry in place until the connection ends or the user manages the list.
This protects entries also used by WeeChat or other scripts. Only replies to
Surtr Alert's own redirected queries are consumed; unrelated raw 303/732/733
messages do not change its state. Concurrent clients/scripts and real server
behavior should still be exercised in the target WeeChat environment.

Maintainer regression commands:

```bash
uv run --with pytest python -m pytest -q tests/test_friend_presence.py
uv run --with pytest python -m pytest -q tests
```

In WeeChat 4.10.5, check initial load/reload and reconnection silence, friends
without shared channels, all three networks with `ison`, simultaneous `/notify`
and manual ISON/MONITOR queries, and XFCE/X11 focus suppression with Kitty.
`/alert test`, asynchronous delivery, sound and expiration are unchanged.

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
compilation or syntax checks. To run the focused configuration and affected regression tests:

```bash
uv run --with pytest python -m pytest -q tests/test_configuration_consistency.py tests/test_friend_presence.py tests/test_irc_events.py tests/test_notification_customization.py
```

Because the script depends on WeeChat's Python API, full behavior should be tested inside WeeChat.

## License

MIT License. See [LICENSE](LICENSE).

### Advanced notification customization

All settings below use the `plugins.var.python.surtr_alert.` prefix. Existing
settings are preserved; obsolete options are handled as described in the legacy
configuration migration section.

| Setting | Default | Meaning |
| --- | --- | --- |
| `sound.pv` | empty | Private message sound file |
| `sound.mention` | empty | Nickname mention sound file |
| `sound.notice` | empty | Notice sound file |
| `sound.join` | empty | Friend connection sound file |
| `sound.quit` | empty | Friend disconnection sound file |
| `dnd.enabled` | `off` | Suppress all notification delivery and sounds |
| `dnd.until` | `0` | Unix expiration timestamp in seconds; `0` means indefinite |
| `privacy.enabled` | `off` | Hide message content in all delivery methods |

Event sound files take precedence over the global sound configuration. An empty,
invalid, unreadable or unavailable event file falls back to the existing
`sound.cmd`, then `sound.file`/automatic selection behavior. A configured
`sound.cmd` retains its existing precedence and validation. File playback tries
`ffplay`, `paplay`, `aplay` (WAV only), then `canberra-gtk-play`. Paths may contain spaces
and expand `~`; they must identify readable regular files. Arguments are passed
literally without a shell. All sounds remain asynchronous and respect
`sound.enabled`. File format support depends on the selected player; playback
failures do not retry another sound.

```text
/set plugins.var.python.surtr_alert.sound.pv "/home/user/sounds/private message.oga"
/set plugins.var.python.surtr_alert.sound.mention "/home/user/sounds/mention.wav"
```

```text
/alert dnd on
/alert dnd off
/alert dnd 30
/alert dnd status
/alert privacy on
/alert privacy off
/alert privacy status
```

DND supports indefinite activation or an integer duration of 1–10080 minutes
(up to seven days). Invalid commands leave settings unchanged. Timed DND uses
an absolute wall-clock deadline, checked every second and before delivery, so
it survives script reloads and expires while idle. System clock adjustments
can change its effective duration. Modes use native WeeChat plugin settings;
normal WeeChat configuration saving applies across application restarts.
Malformed DND booleans enable suppression; malformed deadlines keep it active
indefinitely until corrected or disabled. Friend tracking, presence revisions,
and polling continue while notifications are suppressed. `/alert test` also
respects DND, and suppressed events are not replayed or added to cooldown.

Privacy replaces private message, mention and notice content with
`[content hidden]`, preserving the sender and event title, including channel
context where applicable. Terminal delivery, desktop notifications, Zenity,
log files and fallbacks all receive the protected text. Process output and
message bodies are never included in debug output. Friend presence alerts keep
their status information. Malformed privacy booleans enable protection.

Enabling either mode, through commands or `/set`, discards queued focus checks
and cancels pending notification/sound process hooks. Stale callbacks cannot
resume fallback delivery after the mode is disabled. Privacy therefore drops
pending alerts when enabled. Cancellation cannot retract desktop notifications
already accepted by the desktop service, audio already played, or log entries
already written by a worker. Existing logs and WeeChat's own message buffers or
logging are outside this plugin's privacy protection.

Targeted maintainer regression commands:

```sh
uv run --with pytest pytest tests/test_notification_customization.py
uv run --with pytest pytest tests/test_notification_customization.py tests/test_notification_delivery.py tests/test_smart_notifications.py tests/test_irc_events.py tests/test_friend_presence.py
```
