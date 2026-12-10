# Troubleshooting

Run `/alert doctor` in WeeChat. It uses English labels, native colors and compact
sections. Green **Available** means the named evidence exists (an executable,
service response, or local fact); red **Missing** means that particular resource
was absent; yellow **Unsupported** means no supported mechanism applies;
yellow **Unverified** means hints only, missing probe tools, failed queries or
timeouts. Read the detail: an available executable is not a working backend.

External probes are asynchronous with a two-second limit per process. Results
arrive after the initial report. Doctor neither sends test notifications nor
plays sounds, installs software, starts services, changes settings, nor prints
raw process output, message contents or environment variable values. DND/privacy
changes may cancel pending probes along with existing pending processes; rerun
doctor after changing modes. `/alert test` performs actual configured delivery
and honors DND and sound.enabled, while intentionally bypassing focus/cooldown.

## Missing desktop notifications

`notify-send` may exist while `org.freedesktop.Notifications` has no owner on
the current session bus. Doctor's optional `gdbus` probe checks NameHasOwner:
false means **Missing at that instant**, not that no activatable service is
installed. True proves ownership, not rendering. A bus failure or timeout is
**Unverified**, not proof that the notification service is missing.

Check your desktop's notification settings and user-session service. Run
WeeChat in the intended user session. Do not blindly copy bus addresses or
start multiple notification daemons. WSLg may lack this service; Dunst warnings
are not proof of a usable backend. Keep a fallback:

```text
/set plugins.var.python.surtr_alert.method.primary notify-send
/set plugins.var.python.surtr_alert.method.fallback terminal
```

Alternatively use `log`. Each distinct configured method is attempted at most
once. Nonzero exits, failed hooks and process timeouts use existing fallback.
A timed-out external backend may already have displayed a notification; no
client can retract that uncertain delivery. Desktop services may also apply
their own sound policy; disable their sound if it duplicates the plugin sound.
Zenity dismissal/expiration keeps its existing success semantics.

## Audio

Doctor lists players separately from audio hints. Optional `pactl info` success
proves a responding Pulse protocol service, including PipeWire compatibility,
not an audible output route. Inspect mute, selected sink, volume and file codec
support locally. ALSA device hints do not prove permissions or an available
output. Use a readable WAV with `aplay`; use another player for other formats.

In WSLg check the supplied Pulse endpoint and WSLg session health; do not assume
ALSA devices exist. A failed player exits quietly (generic debug message only)
and never restarts visual delivery or another sound. No default theme files
means silence unless Canberra can resolve its message event. Set a custom file:

```text
/alert soundfile /absolute/path/to/message.wav
/set plugins.var.python.surtr_alert.sound.pv /absolute/path/to/private.wav
```

Custom `sound.cmd` remains a direct executable plus literal arguments, with no
shell expansion. Missing optional tools never prevent loading. DND, focus
suppression and sound.enabled still govern whether a sound is attempted.

## Focus

Only an eligible X11 session with xprop uses active-window/title validation.
Wayland, Windows Terminal and headless environments fail open, so alerts are
not lost because focus cannot be established. DISPLAY alone is insufficient.
After a failed active-window query, checks pause for 60 seconds. There is no
universal Wayland focus support and no Windows focus bridge.

## Maintainer validation

The maintainer reports **350 automated tests passed in 0.99 seconds**.
Notifications, sound, X11 focus suppression, doctor and the startup banner were
verified on CachyOS with XFCE/X11, WeeChat 4.10.5, Python 3.14.10 and Kitty.
See [compatibility](compatibility.md) for the limits of this evidence.

To repeat the focused regression suite:

```sh
uv run --with pytest python -m pytest -q tests/test_platform_compatibility.py tests/test_notification_delivery.py tests/test_smart_notifications.py tests/test_notification_customization.py tests/test_configuration_consistency.py tests/test_irc_events.py tests/test_friend_presence.py
```

For future regression checks and environments not yet verified:

- Native X11: doctor, real desktop alert, focus/unfocus with matching title,
  missing xprop, stale DISPLAY, notification service failure and recovery.
- Native Wayland: doctor, working graphical delivery and fail-open focus;
  confirm XWayland does not cause unwanted suppression.
- WSL2/WSLg Ubuntu 24.04 with WeeChat 4.1.1: missing service warning, configured
  fallback exactly once, existing working Linux backend, Pulse audio at the
  WSLg endpoint, Windows Terminal and Linux terminal focus limitations.
- Headless: no optional tools, terminal/log delivery, no graphical assumptions,
  no default sound file, and startup without optional dependencies.
- Arch/CachyOS, Ubuntu/Debian, Mint, Fedora, openSUSE: check the applicable package instructions,
  Python plugin loading, real selected notification service, PulseAudio or
  PipeWire compatibility, and ALSA WAV where available.
- WeeChat 4.10.5: repeat the verified CachyOS workflows; compare configuration
  before/after load and doctor, custom event sounds, DND, privacy, anti-spam and
  independent friend presence on two servers.

For all environments, test timeout/missing executables, sound disabled, unreadable
custom files, no sound theme, and existing user settings. Confirm UI colors and
that no private content or raw diagnostic output is printed. Test suites mock
processes; they cannot certify real compositor, D-Bus or audio behavior.
