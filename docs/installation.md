# Installation

Surtr Alert needs WeeChat with Python scripting support and no third-party
Python modules. WeeChat 4.1.1 is a **targeted minimum**, not an
integration-validated minimum. Python 3.9–3.14 have automated test coverage;
this does not establish real WeeChat integration on each version. See [compatibility](compatibility.md) for the
maintainer's tested environment.

## Required packages

Run the commands for your distribution in a terminal, outside WeeChat. Package
availability does not establish successful Surtr Alert integration testing.

### Arch Linux / CachyOS

```sh
sudo pacman -Syu weechat python
```

The [Arch package](https://archlinux.org/packages/extra/x86_64/weechat/)
lists Python as an optional scripting dependency; it is required for this script.

### Ubuntu 24.04 / Debian

```sh
sudo apt update
sudo apt install weechat weechat-python
```

`weechat-python` supplies the Python plugin and its runtime dependencies. See
[Ubuntu's Python plugin package](https://packages.ubuntu.com/weechat-python)
and [WeeChat's Debian package guidance](https://weechat.org/download/debian/).
The commands above use your configured distribution repositories. WeeChat's
upstream repository is separate; follow its official instructions only if you
need a newer version than your distribution provides.

For **Linux Mint**, follow the instructions for its corresponding Ubuntu base
release. Check that the installed versions meet the targeted minimums.

### Fedora 44

```sh
sudo dnf install weechat python3
```

The Python plugin is included in the WeeChat package; no separate
`weechat-python` package is needed. See the
[official Fedora package page](https://packages.fedoraproject.org/pkgs/weechat/weechat/).

### openSUSE — unverified guidance

Package candidates are `weechat` and `python3`. The Python plugin packaging and
package names must be confirmed for your openSUSE release before installation.
No verified installation command or integration result is provided for openSUSE.

## Optional packages

Terminal and log delivery need none of these tools. Install only what you use.
The commands below provide desktop notification clients, X11 focus queries,
audio utilities, and diagnostic probes; they do not configure working services.
Optional package names remain release-dependent and should be checked if your
package manager cannot find them.

Arch / CachyOS:

```sh
sudo pacman -S --needed libnotify xorg-xprop libpulse glib2 sound-theme-freedesktop
# Optional dialog fallback and ALSA player:
sudo pacman -S --needed zenity alsa-utils
```

Ubuntu 24.04 / Debian / corresponding Linux Mint base:

```sh
sudo apt install libnotify-bin x11-utils pulseaudio-utils libglib2.0-bin sound-theme-freedesktop
# Optional dialog fallback and ALSA player:
sudo apt install zenity alsa-utils
```

Fedora 44:

```sh
sudo dnf install libnotify xprop pulseaudio-utils glib2 sound-theme-freedesktop
# Optional dialog fallback and ALSA player:
sudo dnf install zenity alsa-utils
```

For openSUSE, unverified optional candidates are `libnotify-tools`, `zenity`,
`xprop`, `glib2-tools`, `pulseaudio-utils` and `alsa-utils`. Verify names first.
`ffplay` is another supported player; its package and repository availability
vary by distribution and are not required by the commands above.

`notify-send` needs a notification service on the same session bus. Prefer the
service supplied by your desktop. Zenity needs a working graphical connection.
`xprop` supports eligible X11 focus checks only; `gdbus` and `pactl` are optional
doctor probes.

Audio requires a player and a usable audio connection: PulseAudio, PipeWire's
PulseAudio compatibility service, or ALSA. Do not replace a working PipeWire
setup just to obtain `paplay`. Theme files are optional; readable custom files
are supported. ALSA automatic playback selects WAV, not Ogg.

## Install and load the script

In WeeChat, find the data directory used by your current profile:

```text
/echo ${weechat_data_dir}
```

In a terminal, change to the directory containing the downloaded
`surtr_alert.py`. Set `surtr_data_dir` to the path printed above. The default
below is common; replace it for custom data directories, `--dir` profiles or
older installations using `~/.weechat`.

```sh
surtr_data_dir="${XDG_DATA_HOME:-$HOME/.local/share}/weechat"
mkdir -p "$surtr_data_dir/python"
cp surtr_alert.py "$surtr_data_dir/python/surtr_alert.py"
```

Then, inside WeeChat:

```text
/python load surtr_alert.py
/alert doctor
```

If `/python` is unavailable, try `/plugin load python`. If loading fails, check
the required Python plugin package for your distribution.

## Autoload

In the same terminal, with `surtr_data_dir` still set to your actual directory:

```sh
mkdir -p "$surtr_data_dir/python/autoload"
ln -s ../surtr_alert.py "$surtr_data_dir/python/autoload/surtr_alert.py"
```

The link loads the script on future WeeChat starts. If the destination already
exists, inspect it first; keep a correct existing link instead of adding a
second copy. The link ensures future updates use the same script file.

## Update

Obtain the new `surtr_alert.py`, then repeat the copy command above from its
directory, using the same `surtr_data_dir`. Inside WeeChat:

```text
/python reload surtr_alert
/alert doctor
```

Existing plugin settings are preserved. The autoload link needs no update.

## WSL2 and WSLg

Install Linux packages for the distribution inside WSL. Keep working WSLg
configuration: do not overwrite DISPLAY, WAYLAND_DISPLAY or PULSE_SERVER with
copied values. `/mnt/wslg/PulseServer` is a useful hint, not proof of playback.
WSLg does not guarantee an `org.freedesktop.Notifications` owner. If desktop
notifications fail, retain/configure terminal or log fallback. Dunst has shown
X11/compositor warnings in the reported environment and is not a prescribed fix.
No Windows software, PowerShell module or Windows notification bridge is needed.

## Headless Linux

WeeChat and its Python support suffice. Configure explicitly if desired:

```text
/set plugins.var.python.surtr_alert.method.primary terminal
/set plugins.var.python.surtr_alert.method.fallback log
/set plugins.var.python.surtr_alert.sound.enabled off
```

Log delivery uses the existing `~/.weechat/logs/surtr_alert.log` location, even
when WeeChat itself uses an XDG data directory. Ensure this path is writable.
These examples modify configuration only when entered by the user. Loading the
script or running doctor does not replace existing methods or sound settings.
