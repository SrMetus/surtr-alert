# Surtr Alert

[![CI](https://github.com/SrMetus/surtr-alert/actions/workflows/ci.yml/badge.svg)](https://github.com/SrMetus/surtr-alert/actions/workflows/ci.yml)

Surtr Alert **3.0.0** is a lightweight Linux notification plugin for WeeChat.
A single Python file connects IRC activity to desktop notifications, terminal
messages, local logs and optional sounds, using native WeeChat APIs and no
third-party Python runtime dependencies.

## Features

- Channel mentions, private messages and IRC notices, with channel/nick filters.
- Independent friend presence per IRC server using MONITOR and ISON.
- Asynchronous delivery through `notify-send`, with terminal, Zenity or log fallbacks.
- Custom sounds, including separate sounds for each event type.
- Do not disturb (DND), message privacy, X11 focus suppression and anti-spam.
- Native WeeChat configuration, English commands and `/alert doctor` diagnostics.

## Requirements and installation

Required: Linux, WeeChat with Python scripting support, and Python 3.9 or newer
within the tested **3.9–3.14** range. WeeChat **4.1.1** is the targeted minimum;
real integration has been verified on **4.10.5**, not on the minimum version.

Optional tools depend on the features you use:

| Feature | Requirements |
| --- | --- |
| Desktop notifications | `notify-send` and a working session notification service |
| Dialog delivery | `zenity` and a graphical session |
| X11 focus suppression | `xprop` and a compatible X11 window manager |
| Sound | `ffplay`, `paplay`, `aplay` (WAV), or `canberra-gtk-play`, plus working audio |
| Additional doctor probes | `gdbus` and `pactl` |

Terminal and log delivery require no optional tools. See the
[installation guide](docs/installation.md) for distribution packages, autoload,
custom data directories and updates.

Download `surtr_alert.py` from this repository. Inside WeeChat, find your data
directory with `/echo ${weechat_data_dir}`, then copy the file into its `python/`
subdirectory. Inside WeeChat:

```text
/python load surtr_alert.py
/alert doctor
/alert help
/alert test
```

`/alert test` sends a real notification using your settings. It bypasses focus
and cooldown checks but honors DND and the sound switch.

## Commands and configuration

| Command | Purpose |
| --- | --- |
| `/alert` / `/alert config` | Status / effective settings |
| `/alert on` / `/alert off` | Enable / disable notifications |
| `/alert method notify-send` | Select delivery (`terminal`, `zenity`, `log` also available) |
| `/alert sound on` / `/alert sound off` | Enable / disable sounds |
| `/alert ignore add <nick>` | Ignore a sender (`del` and `list` also available) |
| `/alert channel add <channel>` | Filter channels (`del`, `list`, `clear` also available) |
| `/alert debug on` / `/alert debug off` | Toggle diagnostics logging |
| `/alert help` / `/help alert` | Complete command reference |

Settings use `plugins.var.python.surtr_alert.*` and normal WeeChat saving:

```text
/set plugins.var.python.surtr_alert.notify.mention on
/set plugins.var.python.surtr_alert.notify.pv on
/set plugins.var.python.surtr_alert.notify.notice on
/set plugins.var.python.surtr_alert.method.primary notify-send
/set plugins.var.python.surtr_alert.method.fallback terminal
/set plugins.var.python.surtr_alert.notification.timeout 5000
/save
```

The notification service ultimately controls desktop expiration. To inspect all
raw settings, use `/set plugins.var.python.surtr_alert.*`. Notification switches
`notify.mention`, `notify.pv`, `notify.notice` and `notify.join` default to `on`;
`notify.quit` defaults to `off`.

`filters.channels` is a comma-separated channel list (empty means all channels);
`filters.ignore_nicks` is a comma-separated ignored-nick list. The channel and
ignore commands manage these settings. `/alert channel clear` restores all
channels. `sound.enabled` and `debug` correspond to the sound and debug commands.

### Per-server friend presence

Use the exact WeeChat server name in place of `<server>`:

```text
/alert friend add <nick> -server <server>
/alert friend del <nick> -server <server>
/alert friend list -server <server>
/alert friend status -server <server>
/set plugins.var.python.surtr_alert.presence.method.<server> ison
/set plugins.var.python.surtr_alert.presence.poll_interval.<server> 30
/set plugins.var.python.surtr_alert.notify.quit on
```

Omit `-server` in an IRC buffer to use its server. Lists are stored separately
in `friends.list.<server>`; unconfigured servers start empty. Global
`presence.method` defaults to `auto` (advertised MONITOR with ISON fallback),
with a 30-second `presence.poll_interval`. Per-server overrides are optional.
Use `ison` for unreliable MONITOR implementations; `monitor` requires advertised
support. Both MONITOR modes use ISON snapshots to reconcile presence.

The first observation is silent. `notify.join` controls subsequent offline →
online alerts; `notify.quit` controls online → offline alerts. Channel JOIN/PART
is not friend presence. Status shows the last observation, not a live query.
Friends track nicknames, not accounts, and do not need to share a channel.

### Custom sounds

```text
/alert soundfile /path/to/notification.wav
/set plugins.var.python.surtr_alert.sound.pv "/path/to/private message.oga"
/set plugins.var.python.surtr_alert.sound.mention /path/to/mention.wav
/alert soundfile clear
```

Event overrides also support `sound.notice`, `sound.join` and `sound.quit`.
Readable event files take precedence over global settings; otherwise the plugin
uses `sound.cmd`, then `sound.file` or automatic selection. Playback depends on
the selected player's format support. `sound.cmd` accepts a direct executable
and literal arguments, without shell expansion.

### DND, privacy, focus and anti-spam

```text
/alert dnd 30
/alert dnd on
/alert dnd off
/alert dnd status
/alert privacy on
/alert privacy off
/alert privacy status
/set plugins.var.python.surtr_alert.focus.suppress on
/set plugins.var.python.surtr_alert.focus.window_title weechat
/set plugins.var.python.surtr_alert.antispam.enabled on
/set plugins.var.python.surtr_alert.antispam.cooldown 5
```

DND suppresses delivery and sound indefinitely or for 1–10080 minutes; friend
tracking continues. Timed DND survives reloads. The commands manage
`dnd.enabled`, `dnd.until` (Unix expiration time; `0` means indefinite) and
`privacy.enabled`. Privacy replaces message bodies
with `[content hidden]` in every delivery method, retaining sender and context.
It does not redact existing notifications, logs or WeeChat buffers.

X11 focus suppression compares the exact, case-sensitive active window title.
Use a stable, unique terminal title. Unsupported or failed focus checks permit
notifications. Anti-spam defaults to five seconds per server, sender and event
type; channels share that cooldown. Suppressed events are not replayed.

## Upgrading from 2.1

Replace the installed file, run `/python reload surtr_alert`, then `/alert doctor`.
Review the [3.0.0 migration notes](CHANGELOG.md#breaking-changes-and-migration)
before upgrading. In particular:

- `/alert amigo` has been removed; use `/alert friend`.
- Legacy global `friends.list` stays stored but is inactive. Inspect it with
  `/set plugins.var.python.surtr_alert.friends.list`, then add each intended nick
  using `/alert friend add <nick> -server <server>`. Verify each server list before
  optionally removing the legacy key. Existing per-server lists are preserved.
- Shell-based `sound.cmd` settings must become direct executable invocations.

## Diagnostics and known limitations

`/alert doctor` reports platform, WeeChat/Python versions, delivery tools,
service evidence, audio and focus capability. Its bounded probes run
asynchronously. Available tools or display variables do not prove working
notifications or audio. See [troubleshooting](docs/troubleshooting.md) and
[compatibility evidence](docs/compatibility.md).

- Previously verified integration: CachyOS, XFCE/X11, Kitty, WeeChat 4.10.5,
  Python 3.14.10. For the final 3.0.0 candidate, the maintainer also confirmed
  successful loading, the startup banner and `/alert doctor` on CachyOS with
  WeeChat 4.10.5.
- Other distributions, Wayland, WSL/WSLg and headless integration remain pending
  in [issue #18](https://github.com/SrMetus/surtr-alert/issues/18).
- Native Wayland and Windows Terminal focus suppression are unsupported; X11
  title matching is heuristic, especially with remote terminals or multiplexers.
- Presence detection can be delayed by polling, large lists or server throttling.
  Ambiguous ISON failures pause polling until reconnection. MONITOR entries are
  shared with other clients/scripts and are not removed when friends are deleted.
- Desktop services control rendering and expiration; sound needs usable audio.
  Log delivery retains the path `~/.weechat/logs/surtr_alert.log`.

## Local testing

The maintainer validated the final **3.0.0 release candidate locally**: **350
tests passed on each of Python 3.9–3.14**, totaling **2100 successful test
executions**. Per-version timings are recorded in the
[compatibility guide](docs/compatibility.md#verified-maintainer-results).
Previous CI runs also recorded 2100 successful executions; **final release CI
is still pending**.
Tests mock WeeChat and process hooks and do not establish desktop integration.

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run:

```sh
uv run --isolated --no-project --python 3.14 --with pytest==8.4.2 python -m pytest -q tests
```

To repeat the unchanged [CI matrix](.github/workflows/ci.yml) locally:

```sh
for version in 3.9 3.10 3.11 3.12 3.13 3.14; do
    uv run --isolated --no-project --python "$version" --with pytest==8.4.2 python -m pytest -q tests || exit "$?"
done
```

uv may download the requested interpreter and test-only dependencies. No project
installation or third-party Python runtime dependency is required.

## Contributing and license

Report bugs and propose changes through the
[GitHub issue tracker](https://github.com/SrMetus/surtr-alert/issues). Include
reproduction steps and relevant versions without private IRC content. Follow
[AGENTS.md](AGENTS.md), keep changes focused and include regression tests for bugs.
Maintainers run validation with uv.

Copyright © 2026 Sebastian Gaggero. Licensed under the [MIT License](LICENSE).
See [CHANGELOG.md](CHANGELOG.md) and [v3.0.0 release notes](RELEASE_NOTES.md).
Surtr Alert is not claimed to be accepted into the official WeeChat script repository.
