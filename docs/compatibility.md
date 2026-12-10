# Compatibility and evidence

## Verified maintainer results

The maintainer reports **350 automated tests passed in 0.99 seconds** and
successful manual checks on **CachyOS with XFCE/X11, WeeChat 4.10.5,
Python 3.14.10 and Kitty**. Desktop notifications, sound, X11 focus suppression
and `/alert doctor` work in this environment. The startup banner includes
`🩺 Diagnostics: /alert doctor` immediately after the commands line.

WeeChat 4.1.1 and Python 3.9 remain **targeted minimum versions**, not validated
minimum versions. Automated tests, API review and confirmed package availability
do not establish integration compatibility with other environments.

## API compatibility

The existing process API is retained: `hook_process`, `func:` workers,
`hook_process_hashtable` with separate `argN` values and bounded timeouts.
The [official API reference](https://weechat.org/files/doc/stable/weechat_plugin_api.en.html#_hook_process_hashtable)
documents `argN` since 0.4.0 and process API updates in 1.5, preceding 4.1.1.
This change requires no API introduced after 4.1.1. Process hook absence or
creation failure uses the existing error/fallback path. Existing native signal,
configuration, timer, IRC parsing and presence APIs remain unchanged. Versions
older than 4.1.1 are outside the supported target; the oldest actually validated
version is 4.10.5 in the environment listed above.

## Environment coverage

| Environment | Evidence and limitations |
| --- | --- |
| CachyOS, XFCE/X11, Kitty; WeeChat 4.10.5; Python 3.14.10 | Maintainer-verified notifications, sound, focus suppression, doctor and startup banner |
| Ubuntu 24.04 LTS, WeeChat 4.1.1, WSL2 + WSLg | Observed Pulse endpoint, initially missing notification service and Dunst warnings; this implementation's integration remains unverified |
| Other native X11 desktops | Integration unverified; validate focus with the local window manager |
| Native Wayland / XWayland | Integration unverified; native Wayland focus unsupported and fails open |
| Windows Terminal | Windows focus unsupported; no X11 focus queries when WT_SESSION identifies it |
| Headless / SSH | Integration unverified; terminal/log are intended fallbacks; remote display hints may be stale |
| Arch, Ubuntu, Debian, Mint, Fedora | Package guidance available; Surtr Alert integration unverified |
| openSUSE | Package guidance and integration unverified |

WSL detection uses kernel identifiers or WSL_INTEROP. WSLg directories,
display variables, audio sockets and device directories are only hints. A WSL
Linux X11 desktop is not globally disabled: an X11 candidate can still use the
validated query. Windows Terminal without WT_SESSION cannot be positively
identified; native Windows focus is never queried. WSLg/Wayland focus is not
claimed to work. X11 title matching remains heuristic (including remote
terminals and multiplexers), not proof of which pane the user is reading.

Failed X11 active-window queries back off for 60 seconds, without repeated
warnings, and release notifications. Unsupported sessions are never queried.
Executable results are cached; `/alert doctor` refreshes that cache after tools
are installed or removed. Diagnostic service results are snapshots and do not
disable future delivery, so a newly started service can recover immediately.

Audio discovery tries readable freedesktop theme files in the user's local
share directory, `/usr/local/share`, and `/usr/share`, then the optional Canberra
message event. It does not enumerate arbitrary sound themes. Per-event and
global custom sounds retain precedence. Installed-player fallback occurs during
selection; a started player is never retried after failure/timeout because it
may already have produced sound. No audible playback guarantee is inferred
from a successful server query. PulseAudio compatibility covers PipeWire;
native PipeWire-only installations need Pulse compatibility or another player.
