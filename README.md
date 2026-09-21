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

A basic syntax check can be run with:

```bash
python -m py_compile surtr_alert.py
```

Because the script depends on WeeChat's Python API, full behavior should be tested inside WeeChat.

## License

MIT License. See [LICENSE](LICENSE).
