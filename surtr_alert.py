# -*- coding: utf-8 -*-
#
# surtr_alert.py - Plugin de notificaciones para WeeChat (Linux nativo)
# Versión: 2.1
# Autor: Surtr
#
# Descripción:
#   Notifica cuando te nombran, recibes PV, notice o se conecta un amigo.
#   Usa el sistema de configuración nativo de WeeChat.
#

import weechat
import shlex
import shutil
import os
import re
import time
import json
from pathlib import Path

# ------------------------------------------------------------
# CONSTANTES
# ------------------------------------------------------------

SCRIPT_NAME = "surtr_alert"
SCRIPT_AUTHOR = "Sebastian Gaggero"
SCRIPT_VERSION = "2.1"
SCRIPT_LICENSE = "MIT"
SCRIPT_DESC = "Notificaciones inteligentes para IRC"

# Opciones de configuración (usando el sistema nativo de WeeChat)
OPTIONS = {
    # Notificaciones
    "notify.mention": "on",
    "notify.pv": "on",
    "notify.notice": "on",
    "notify.join": "on",
    "notify.quit": "off",
    "notification.timeout": "5000",  # Desktop expiration in milliseconds
    "focus.suppress": "on",
    "focus.window_title": "weechat",
    "antispam.enabled": "on",
    "antispam.cooldown": "5",
    
    # Métodos
    "method.primary": "notify-send",  # terminal, notify-send, zenity, log
    "method.fallback": "terminal",
    
    # Sonido
    "sound.enabled": "on",
    "sound.cmd": "",  # Auto-detectar si está vacío
    "sound.file": "",  # Ruta opcional a un sonido personalizado
    
    # Amigos (lista separada por comas)
    "friends.list": "",
    
    # Filtros
    "filters.channels": "",  # Canales a monitorizar (vacío = todos)
    "filters.ignore_nicks": "NickServ,ChanServ,MemoServ",
    
    # General
    "debug": "off",
}

# Variables globales
friends = set()
ignore_nicks = set()
monitored_channels = set()
my_nick = ""
debug = False

# Cache both available and missing executables until the script is reloaded.
program_cache = {}
pending_processes = {}
process_sequence = 0
PROCESS_TIMEOUT = 2000
SOUND_TIMEOUT = 30000
FOCUS_TIMEOUT = 500
SMART_CACHE_LIMIT = 1024
cooldown_cache = {}
focus_pending = None

# ------------------------------------------------------------
# FUNCIONES DE UTILIDAD
# ------------------------------------------------------------

def get_config(key, default=None):
    """Obtiene una opción de configuración de WeeChat."""
    option = f"plugins.var.python.{SCRIPT_NAME}.{key}"
    value = weechat.config_get(option)
    if value:
        return weechat.config_string(value)
    return default

def set_config(key, value):
    """Establece una opción de configuración en WeeChat."""
    option = f"plugins.var.python.{SCRIPT_NAME}.{key}"
    weechat.config_set_plugin(key, value)

def debug_log(msg):
    """Registra mensajes de depuración si debug está activado."""
    if debug:
        weechat.prnt("", f"🐛 [SurtrAlert] {msg}")

def get_current_nick(server=""):
    """Return the current nick for the event's server, without a fallback."""
    global my_nick
    nick = weechat.info_get("irc_nick", server) or ""
    if not server:
        my_nick = nick
    return nick

def find_program(name):
    """Resolve an executable without spawning a process; cache misses too."""
    if name not in program_cache:
        program_cache[name] = shutil.which(os.path.expanduser(name))
    return program_cache[name]


def detect_sound_system():
    """Select an installed audio player without executing detection commands."""
    for program in ("paplay", "aplay", "canberra-gtk-play"):
        if find_program(program):
            return program
    return None


def get_sound_command():
    """Return an argument list; custom commands never receive shell expansion."""
    sound_cmd = get_config("sound.cmd", "")
    if sound_cmd:
        try:
            arguments = shlex.split(sound_cmd)
        except ValueError:
            debug_log("Invalid sound.cmd quoting")
            return []
        # Direct shell invocations are not supported either.
        shells = {"sh", "bash", "dash", "zsh", "fish", "ksh", "csh", "tcsh"}
        if not arguments or Path(arguments[0]).name in shells:
            debug_log("sound.cmd must name an audio executable")
            return []
        return arguments

    sound_file = get_config("sound.file", "").strip()
    if sound_file:
        sound_file = os.path.abspath(os.path.expanduser(sound_file))
        if os.path.isfile(sound_file):
            if find_program("ffplay"):
                return ["ffplay", "-nodisp", "-autoexit", "-loglevel",
                        "quiet", sound_file]
            if find_program("paplay"):
                return ["paplay", sound_file]
        else:
            debug_log("Custom sound file not found")

    system = detect_sound_system()
    if system == "paplay":
        sound_file = "/usr/share/sounds/freedesktop/stereo/message.oga"
        if not os.path.isfile(sound_file):
            sound_file = "/usr/share/sounds/freedesktop/stereo/complete.oga"
        return [system, sound_file]
    if system == "aplay":
        sound_file = "/usr/share/sounds/alsa/Noise.wav"
        return [system, sound_file if os.path.isfile(sound_file) else "/dev/null"]
    if system == "canberra-gtk-play":
        return [system, "-i", "message", "-d", "weechat"]
    return []


def notification_timeout():
    """Accept positive decimal milliseconds up to one day; otherwise use 5000."""
    value = get_config("notification.timeout", "5000").strip()
    if re.fullmatch(r"[0-9]{1,8}", value):
        duration = int(value)
        if 1 <= duration <= 86400000:
            return duration
    debug_log("Invalid notification.timeout; using 5000 ms")
    return 5000


def start_process(arguments, timeout, completion, log_entry=None,
                  capture_output=False):
    """Start one native async job and retain state until its final callback."""
    global process_sequence
    process_sequence += 1
    token = str(process_sequence)
    pending_processes[token] = {
        "completion": completion, "log_entry": log_entry, "output": "",
        "capture_output": capture_output,
    }
    try:
        if log_entry is not None:
            hook = weechat.hook_process(
                "func:write_notification_log", timeout, "process_cb", token
            )
        else:
            program = find_program(arguments[0])
            if not program:
                raise FileNotFoundError
            options = {
                f"arg{index}": value
                for index, value in enumerate(arguments[1:], start=1)
            }
            # Without argN, WeeChat splits command; quote a path with spaces.
            command = program if options else shlex.quote(program)
            hook = weechat.hook_process_hashtable(
                command, options, timeout, "process_cb", token
            )
        if not hook:
            raise RuntimeError("Process hook unavailable")
    except Exception:
        job = pending_processes.pop(token, None)
        if job is not None:
            job["completion"](weechat.WEECHAT_HOOK_PROCESS_ERROR, "")


def process_cb(data, command, return_code, out, err):
    """Ignore partial results and consume each final result exactly once."""
    job = pending_processes.get(data)
    if job is None:
        return weechat.WEECHAT_RC_OK
    if job["log_entry"] is not None or job["capture_output"]:
        # Capture only explicit query output or the log worker's short status.
        if isinstance(out, bytes):
            out = out.decode("utf-8", errors="replace")
        limit = 16384 if job["capture_output"] else 16
        job["output"] = (job["output"] + out)[:limit]
    if return_code == weechat.WEECHAT_HOOK_PROCESS_RUNNING:
        return weechat.WEECHAT_RC_OK
    pending_processes.pop(data)
    job["completion"](return_code, job["output"])
    return weechat.WEECHAT_RC_OK


def write_notification_log(data):
    """Run file I/O in WeeChat's child process, returning a status string."""
    try:
        title, message = pending_processes[data]["log_entry"]
        log_dir = Path.home() / ".weechat" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "surtr_alert.log").open("a", encoding="utf-8") as stream:
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            stream.write(f"{timestamp} [{title}] {message}\n")
        return "ok"
    except Exception:
        return "error"


def sound_finished(return_code, output):
    """Report audio failures without retrying or exposing process output."""
    if return_code != 0:
        debug_log("Sound process failed or timed out")


def play_notification_sound():
    """Play configured audio asynchronously, without invoking a shell."""
    if get_config("sound.enabled", "on") != "on":
        return
    arguments = get_sound_command()
    if arguments:
        start_process(arguments, SOUND_TIMEOUT, sound_finished)


def finish_notification(state):
    """Play sound once, even if all configured visual delivery methods fail."""
    if not state["finished"]:
        state["finished"] = True
        play_notification_sound()


def delivery_finished(state, method, return_code, output):
    """Advance to fallback only after a final delivery failure."""
    if state["finished"]:
        return
    success = return_code == 0
    if method == "zenity":
        # Closing the displayed dialog or its configured expiration is normal.
        success = return_code in (0, 1, 5)
    elif method == "log":
        success = success and output == "ok"
    if success:
        finish_notification(state)
    else:
        debug_log("Notification method failed or timed out")
        deliver_next(state)


def deliver_next(state):
    """Try each distinct configured method at most once."""
    if not state["methods"]:
        finish_notification(state)
        return
    method = state["methods"].pop(0)
    title, message = state["title"], state["message"]
    completion = lambda code, output: delivery_finished(
        state, method, code, output
    )
    if method == "terminal":
        try:
            weechat.prnt("", f"🔔 {title}: {message}")
        except Exception:
            completion(weechat.WEECHAT_HOOK_PROCESS_ERROR, "")
        else:
            completion(0, "")
    elif method == "log":
        start_process([], PROCESS_TIMEOUT, completion, (title, message))
    elif method == "notify-send":
        start_process(
            [method, "-u", state["urgency"], "-t", str(state["duration"]),
             "-a", "WeeChat", "--", title, message],
            PROCESS_TIMEOUT, completion,
        )
    elif method == "zenity":
        seconds = (state["duration"] + 999) // 1000
        start_process(
            [method, "--info", "--no-markup", f"--title={title}",
             f"--text={message}", f"--timeout={seconds}"],
            seconds * 1000 + PROCESS_TIMEOUT, completion,
        )
    else:
        completion(weechat.WEECHAT_HOOK_PROCESS_ERROR, "")


def send_notification(title, message, urgency="normal"):
    """Deliver asynchronously with one fallback and one sound per event."""
    methods = list(dict.fromkeys([
        get_config("method.primary", "notify-send"),
        get_config("method.fallback", "terminal"),
    ]))
    state = {
        "title": title, "message": message, "methods": methods,
        "urgency": urgency if urgency in ("low", "normal", "critical") else "normal",
        "duration": notification_timeout(), "finished": False,
    }
    deliver_next(state)


def smart_enabled(key):
    """Validate new boolean options without overwriting user settings."""
    value = get_config(key, "on").strip().lower()
    if value not in ("on", "off"):
        debug_log(f"Invalid {key}; using on")
    return value != "off"


def focus_title():
    """Use an exact, case-sensitive title; reject empty/control-filled values."""
    value = get_config("focus.window_title", "weechat")
    if (not value.strip() or len(value) > 1024
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        debug_log("Invalid focus.window_title; using weechat")
        return "weechat"
    return value


def cooldown_seconds():
    """Accept whole seconds from 1 to 86400, defaulting to five."""
    value = get_config("antispam.cooldown", "5").strip()
    if re.fullmatch(r"[0-9]{1,5}", value) and 1 <= int(value) <= 86400:
        return int(value)
    debug_log("Invalid antispam.cooldown; using 5 seconds")
    return 5


def release_notification(event):
    """Reserve the cooldown before starting any asynchronous delivery."""
    key, title, message, urgency = event
    if smart_enabled("antispam.enabled"):
        now = time.monotonic()
        duration = cooldown_seconds()
        for cached_key, timestamp in list(cooldown_cache.items()):
            if now - timestamp >= duration:
                del cooldown_cache[cached_key]
        if key in cooldown_cache:
            return
        if len(cooldown_cache) >= SMART_CACHE_LIMIT:
            del cooldown_cache[next(iter(cooldown_cache))]
        cooldown_cache[key] = now
    else:
        cooldown_cache.clear()
    send_notification(title, message, urgency)


def active_window(output):
    """Accept only a native xprop window-id response, never arbitrary input."""
    match = re.fullmatch(
        r"\s*_NET_ACTIVE_WINDOW\(WINDOW\): window id # (0x[0-9a-fA-F]+)(?:,\s*0x0)*\s*",
        output,
    )
    if match and int(match[1], 16):
        return match[1].lower()
    return None


def window_title(output):
    """Prefer the EWMH title, falling back to the legacy WM_NAME property."""
    for name in ("_NET_WM_NAME", "WM_NAME"):
        match = re.search(
            rf'^{name}\([^\n)]+\) = ("(?:[^"\\\n]|\\.)*")$',
            output, re.MULTILINE,
        )
        if match:
            try:
                return json.loads(match[1])
            except ValueError:
                return None
    return None


def finish_focus(batch, focused):
    """Release each waiting event once; configuration may change mid-query."""
    global focus_pending
    if focus_pending is not batch:
        return
    focus_pending = None
    suppress = (focused and smart_enabled("focus.suppress")
                and focus_title() == batch["title"])
    if not suppress:
        for event in batch["events"]:
            release_notification(event)


def query_focus(batch):
    """Read active window, its title, then confirm the window is still active."""
    def confirmed(code, output):
        # A changed window makes this snapshot uncertain: fail open.
        finish_focus(batch, code == 0 and active_window(output) == batch["id"])

    def titled(code, output):
        if code != 0 or window_title(output) != batch["title"]:
            finish_focus(batch, False)
            return
        start_process(
            ["xprop", "-root", "_NET_ACTIVE_WINDOW"], FOCUS_TIMEOUT,
            confirmed, capture_output=True,
        )

    def selected(code, output):
        window = active_window(output) if code == 0 else None
        if window is None:
            finish_focus(batch, False)
            return
        batch["id"] = window
        start_process(
            ["xprop", "-id", window, "_NET_WM_NAME", "WM_NAME"],
            FOCUS_TIMEOUT, titled, capture_output=True,
        )

    start_process(
        ["xprop", "-root", "_NET_ACTIVE_WINDOW"], FOCUS_TIMEOUT,
        selected, capture_output=True,
    )


def notify_event(server, sender, event_type, title, message, urgency="normal"):
    """Apply shared focus detection and per-server/sender/event throttling."""
    global focus_pending
    event = ((server, sender.lower(), event_type), title, message, urgency)
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if (not smart_enabled("focus.suppress") or not os.environ.get("DISPLAY")
            or session not in ("", "x11") or os.environ.get("WAYLAND_DISPLAY")
            or not find_program("xprop")):
        release_notification(event)
        return
    if focus_pending is not None:
        if len(focus_pending["events"]) < SMART_CACHE_LIMIT:
            focus_pending["events"].append(event)
        else:
            # Under overload, unavailable focus information must fail open.
            release_notification(event)
        return
    focus_pending = {"title": focus_title(), "events": [event]}
    query_focus(focus_pending)

# ------------------------------------------------------------
# DETECCIÓN DE MENCIONES
# ------------------------------------------------------------

def is_mention(msg, server=""):
    """Detect mentions of the current nick on the event's server."""
    nick = get_current_nick(server)
   
    if not nick:
        return False
    
    nick_length = len(nick)
    nick = re.escape(nick)
    # Preserve the existing mention patterns, treating nicknames literally.
    patterns = [
        rf'(?i)@{nick}\b',           # @Surtr
        rf'(?i){nick}[:,!]\s*',      # Surtr: o Surtr, o Surtr!
        rf'(?i)\b{nick}\b',          # Surtr como palabra completa
    ]
    
    # Para nicks cortos (ej: "S") evitar falsos positivos
    if nick_length <= 2:
        patterns = patterns[:2]  # Solo @nick y nick: / nick,
    
    for pattern in patterns:
        if re.search(pattern, msg, re.IGNORECASE):
            return True

    return False

def is_ignored(nick):
    """Verifica si un nick está en la lista de ignorados."""
    global ignore_nicks
    return nick.lower() in ignore_nicks

def is_monitored_channel(channel):
    """Verifica si un canal está en la lista de monitorizados."""
    global monitored_channels
    if not monitored_channels:
        return True  # Si no hay filtro, monitorizar todos
    return channel.lower() in monitored_channels

# ------------------------------------------------------------
# HOOKS (MANEJADORES DE EVENTOS)
# ------------------------------------------------------------

def parse_event(signal, message, command):
    """Parse a server-qualified signal using WeeChat's IRC parser."""
    server, separator, event = signal.partition(",")
    if not separator or not server or event.lower() != f"irc_in_{command.lower()}":
        return "", {}
    parsed = weechat.info_get_hashtable(
        "irc_message_parse", {"message": message, "server": server}
    )
    if not parsed or parsed.get("command") != command or not parsed.get("nick"):
        return server, {}
    return server, parsed


def message_parameters(parsed):
    """Read target and body, including on WeeChat versions before paramN."""
    if "param1" in parsed:
        return parsed["param1"], parsed.get("param2", "")
    # Only split the parser's arguments, never the raw IRC prefix or tags.
    parts = parsed.get("arguments", "").split(" ", 1)
    target = parts[0]
    body = parts[1].lstrip(" ") if len(parts) > 1 else ""
    if body.startswith(":"):
        body = body[1:]
    return target, body


def on_privmsg(data, signal, msg):
    """Route each PRIVMSG to exactly one notification type."""
    try:
        server, parsed = parse_event(signal, msg, "PRIVMSG")
        if not parsed:
            return weechat.WEECHAT_RC_OK
        sender = parsed["nick"]
        target, message = message_parameters(parsed)
        nick = get_current_nick(server)
        if not target or not message or is_ignored(sender):
            return weechat.WEECHAT_RC_OK
        if sender.lower() == nick.lower():
            return weechat.WEECHAT_RC_OK

        if weechat.info_get("irc_is_channel", f"{server},{target}") == "1":
            if (get_config("notify.mention", "on") != "on"
                    or not is_monitored_channel(target)
                    or not is_mention(message, server)):
                return weechat.WEECHAT_RC_OK
            title = f"📢 Mención en {target}"
            event_type = "mention"
            urgency = "normal"
        else:
            # Only messages addressed to this server's nick are private.
            if (not nick or target.lower() != nick.lower()
                    or get_config("notify.pv", "on") != "on"):
                return weechat.WEECHAT_RC_OK
            title = "💬 Mensaje privado"
            event_type = "pv"
            urgency = "normal"

        notify_event(
            server, sender, event_type,
            title,
            f"{sender}: {message[:80]}{'...' if len(message) > 80 else ''}",
            urgency,
        )
    except Exception:
        # Parser/API exceptions may contain private message text.
        debug_log("Unable to process PRIVMSG event")
    return weechat.WEECHAT_RC_OK


def on_notice(data, signal, msg):
    """Notify for a parsed NOTICE, preserving service nick filtering."""
    if get_config("notify.notice", "on") != "on":
        return weechat.WEECHAT_RC_OK
    try:
        server, parsed = parse_event(signal, msg, "NOTICE")
        if not parsed or is_ignored(parsed["nick"]):
            return weechat.WEECHAT_RC_OK
        target, message = message_parameters(parsed)
        if not target or not message:
            return weechat.WEECHAT_RC_OK
        sender = parsed["nick"]
        notify_event(
            server, sender, "notice",
            "📌 Notice",
            f"{sender}: {message[:80]}{'...' if len(message) > 80 else ''}",
            "low",
        )
    except Exception:
        debug_log("Unable to process NOTICE event")
    return weechat.WEECHAT_RC_OK


def on_join(data, signal, msg):
    """Notify when a friend joins, including IRCv3 extended JOIN events."""
    if get_config("notify.join", "on") != "on":
        return weechat.WEECHAT_RC_OK
    try:
        server, parsed = parse_event(signal, msg, "JOIN")
        if not parsed:
            return weechat.WEECHAT_RC_OK
        sender = parsed["nick"]
        channel = parsed.get("channel", "")
        if sender.lower() in friends and channel:
            notify_event(
                server, sender, "join",
                "👋 Amigo conectado",
                f"{sender} se ha conectado a {channel}",
                "normal",
            )
    except Exception:
        debug_log("Unable to process JOIN event")
    return weechat.WEECHAT_RC_OK


def on_quit(data, signal, msg):
    """Notify once per friend QUIT, with or without a quit reason."""
    if get_config("notify.quit", "off") != "on":
        return weechat.WEECHAT_RC_OK
    try:
        server, parsed = parse_event(signal, msg, "QUIT")
        if parsed and parsed["nick"].lower() in friends:
            notify_event(
                server, parsed["nick"], "quit",
                "👋 Amigo desconectado",
                f"{parsed['nick']} se ha ido",
                "low",
            )
    except Exception:
        debug_log("Unable to process QUIT event")
    return weechat.WEECHAT_RC_OK

# ------------------------------------------------------------
# COMANDOS
# ------------------------------------------------------------

def cmd_alert(data, buffer, args):
    """Comando /alert para gestión del plugin."""
    global friends, ignore_nicks, monitored_channels, debug
    
    if not args:
        # Mostrar estado
        weechat.prnt("", "🔔 SURTR ALERT v2.1")
        weechat.prnt("", "━" * 50)
        weechat.prnt("", f"📋 Nick actual: {get_current_nick()}")
        weechat.prnt("", f"👥 Amigos: {', '.join(friends) if friends else '(ninguno)'}")
        weechat.prnt("", f"🚫 Ignorados: {', '.join(ignore_nicks) if ignore_nicks else '(ninguno)'}")
        weechat.prnt("", f"📺 Canales monitorizados: {', '.join(monitored_channels) if monitored_channels else '(todos)'}")
        weechat.prnt("", f"🔊 Sonido: {get_config('sound.enabled', 'on')}")
        weechat.prnt("", f"📡 Método: {get_config('method.primary', 'notify-send')}")
        weechat.prnt("", f"🐛 Debug: {'on' if debug else 'off'}")
        return weechat.WEECHAT_RC_OK
    
    args_parts = args.split(" ", 2)
    cmd = args_parts[0].lower()
    
    # Comando: /alert debug on|off
    if cmd == "debug":
        if len(args_parts) > 1:
            debug = args_parts[1].lower() == "on"
            set_config("debug", "on" if debug else "off")
            weechat.prnt("", f"🐛 Debug: {'ON' if debug else 'OFF'}")
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert amigo add|del|list
    if cmd == "amigo":
        if len(args_parts) < 3:
            weechat.prnt("", "📋 Amigos: " + ", ".join(friends) if friends else "(ninguno)")
            return weechat.WEECHAT_RC_OK
        
        action = args_parts[1].lower()
        nick_friend = args_parts[2].lower()
        
        if action == "add":
            friends.add(nick_friend)
            set_config("friends.list", ",".join(friends))
            weechat.prnt("", f"✅ Amigo añadido: {nick_friend}")
        elif action == "del":
            if nick_friend in friends:
                friends.remove(nick_friend)
                set_config("friends.list", ",".join(friends))
                weechat.prnt("", f"✅ Amigo eliminado: {nick_friend}")
            else:
                weechat.prnt("", f"⚠️ {nick_friend} no está en la lista")
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert ignore add|del|list
    if cmd == "ignore":
        if len(args_parts) < 3:
            weechat.prnt("", "🚫 Ignorados: " + ", ".join(ignore_nicks) if ignore_nicks else "(ninguno)")
            return weechat.WEECHAT_RC_OK
        
        action = args_parts[1].lower()
        nick_ignore = args_parts[2].lower()
        
        if action == "add":
            ignore_nicks.add(nick_ignore)
            set_config("filters.ignore_nicks", ",".join(ignore_nicks))
            weechat.prnt("", f"✅ Ignorado añadido: {nick_ignore}")
        elif action == "del":
            if nick_ignore in ignore_nicks:
                ignore_nicks.remove(nick_ignore)
                set_config("filters.ignore_nicks", ",".join(ignore_nicks))
                weechat.prnt("", f"✅ Ignorado eliminado: {nick_ignore}")
            else:
                weechat.prnt("", f"⚠️ {nick_ignore} no está en la lista")
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert channel add|del|list
    if cmd == "channel":
        if len(args_parts) < 3:
            weechat.prnt("", "📺 Canales monitorizados: " + ", ".join(monitored_channels) if monitored_channels else "(todos)")
            return weechat.WEECHAT_RC_OK
        
        action = args_parts[1].lower()
        channel = args_parts[2].lower()
        if not channel.startswith("#"):
            channel = "#" + channel
        
        if action == "add":
            monitored_channels.add(channel)
            set_config("filters.channels", ",".join(monitored_channels))
            weechat.prnt("", f"✅ Canal añadido: {channel}")
        elif action == "del":
            if channel in monitored_channels:
                monitored_channels.remove(channel)
                set_config("filters.channels", ",".join(monitored_channels))
                weechat.prnt("", f"✅ Canal eliminado: {channel}")
            else:
                weechat.prnt("", f"⚠️ {channel} no está en la lista")
        elif action == "clear":
            monitored_channels.clear()
            set_config("filters.channels", "")
            weechat.prnt("", "✅ Todos los canales eliminados (monitorizará todos)")
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert method <method>
    if cmd == "method":
        if len(args_parts) > 1:
            method = args_parts[1].lower()
            valid_methods = ["terminal", "notify-send", "zenity", "log"]
            if method in valid_methods:
                set_config("method.primary", method)
                weechat.prnt("", f"✅ Método cambiado a: {method}")
            else:
                weechat.prnt("", f"⚠️ Métodos válidos: {', '.join(valid_methods)}")
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert sound on|off
    if cmd == "sound":
        if len(args_parts) > 1:
            state = args_parts[1].lower()
            if state in ["on", "off"]:
                set_config("sound.enabled", state)
                weechat.prnt("", f"🔊 Sonido: {state}")
            else:
                weechat.prnt("", "⚠️ Usa 'on' o 'off'")
        return weechat.WEECHAT_RC_OK

    # Comando: /alert soundfile <ruta|clear>
    if cmd == "soundfile":
        if len(args_parts) > 1:
            value = args_parts[1].strip()
            if value.lower() == "clear":
                value = ""
            set_config("sound.file", value)
            weechat.prnt(
                "",
                f"🔊 Archivo de sonido: {value if value else '(automático)'}"
            )
        else:
            current = get_config("sound.file", "")
            weechat.prnt(
                "",
                f"🔊 Archivo de sonido: {current if current else '(automático)'}"
            )
        return weechat.WEECHAT_RC_OK
    
    # Comando: /alert on|off (todo)
    if cmd == "on" or cmd == "off":
        state = "on" if cmd == "on" else "off"
        for opt in ["notify.mention", "notify.pv", "notify.notice", "notify.join", "notify.quit"]:
            set_config(opt, state)
        weechat.prnt("", f"🔔 Todas las notificaciones: {state}")
        return weechat.WEECHAT_RC_OK
    if cmd == "test":
        send_notification(
            "🧪 SURTR TEST",
            "La notificación funciona correctamente",
            "normal"
        )
        return weechat.WEECHAT_RC_OK
    
    # Ayuda
    weechat.prnt("", "📚 SURTR ALERT - Comandos:")
    weechat.prnt("", "  /alert                   - Muestra estado")
    weechat.prnt("", "  /alert on|off            - Activa/desactiva todo")
    weechat.prnt("", "  /alert debug on|off      - Modo depuración")
    weechat.prnt("", "  /alert method <m>        - terminal|notify-send|zenity|log")
    weechat.prnt("", "  /alert sound on|off      - Activa/desactiva sonido")
    weechat.prnt("", "  /alert soundfile <ruta|clear> - Sonido personalizado")
    weechat.prnt("", "  /alert amigo add|del <n> - Gestiona amigos")
    weechat.prnt("", "  /alert ignore add|del <n>- Gestiona ignorados")
    weechat.prnt("", "  /alert channel add|del <c>- Gestiona canales")
    weechat.prnt("", "  /alert test         - Probar notificación")
    
    return weechat.WEECHAT_RC_OK

# ------------------------------------------------------------
# INICIALIZACIÓN
# ------------------------------------------------------------

def init_plugin():
    """Inicializa el plugin."""
    global friends, ignore_nicks, monitored_channels, debug
    
    # Registrar el plugin
    if not weechat.register(SCRIPT_NAME, SCRIPT_AUTHOR, SCRIPT_VERSION,
                            SCRIPT_LICENSE, SCRIPT_DESC, "", ""):
        return weechat.WEECHAT_RC_ERROR
    
    # Registrar opciones de configuración
    for key, default_value in OPTIONS.items():
        option_name = f"plugins.var.python.{SCRIPT_NAME}.{key}"
        if not weechat.config_is_set_plugin(key):
            weechat.config_set_plugin(key, default_value)
    
    # Cargar configuración
    debug = get_config("debug", "off") == "on"
    
    # Cargar amigos
    friends_str = get_config("friends.list", "")
    friends = set([n.strip().lower() for n in friends_str.split(",") if n.strip()])
    
    # Cargar ignorados
    ignore_str = get_config("filters.ignore_nicks", "NickServ,ChanServ,MemoServ")
    ignore_nicks = set([n.strip().lower() for n in ignore_str.split(",") if n.strip()])
    
    # Cargar canales monitorizados
    channels_str = get_config("filters.channels", "")
    monitored_channels = set([n.strip().lower() for n in channels_str.split(",") if n.strip()])
    
    # Obtener nick actual
    get_current_nick()
    
    # Registrar hooks
    weechat.hook_signal("*,irc_in_privmsg", "on_privmsg", "")
    weechat.hook_signal("*,irc_in_notice", "on_notice", "")
    weechat.hook_signal("*,irc_in_join", "on_join", "")
    weechat.hook_signal("*,irc_in_quit", "on_quit", "")
    
    # Registrar comando
    weechat.hook_command(
        "alert",
        "Surtr Alert - Notificaciones inteligentes para IRC",
        "[on|off|debug|method|sound|soundfile|amigo|ignore|channel|test]",
        "  /alert              - Muestra estado\n"
        "  /alert on|off       - Activa/desactiva todo\n"
        "  /alert debug on|off - Modo depuración\n"
        "  /alert method <m>   - Método: terminal|notify-send|zenity|log\n"
        "  /alert sound on|off - Sonido\n"
"  /alert soundfile <ruta|clear> - Sonido personalizado\n"
        "  /alert amigo add|del <nick> - Gestiona amigos\n"
        "  /alert ignore add|del <nick> - Gestiona ignorados\n"
        "  /alert channel add|del <canal> - Gestiona canales",
        "",
        "cmd_alert",
        ""
    )
    
    # Mensaje de inicio
    weechat.prnt("", "🔔 SURTR ALERT v2.1 cargado")
    weechat.prnt("", f"📋 Nick: {my_nick}")
    weechat.prnt("", f"👥 Amigos: {len(friends)}")
    weechat.prnt("", f"📺 Canales monitorizados: {'todos' if not monitored_channels else len(monitored_channels)}")
    weechat.prnt("", "📚 Usa /alert para configurar")
    weechat.prnt("", "🐛 Usa /alert debug on para depuración")
    
    # Detectar sistema de sonido
    sound_system = detect_sound_system()
    if sound_system:
        debug_log(f"Sistema de sonido detectado: {sound_system}")
    else:
        debug_log("No se detectó sistema de sonido")
    
    return weechat.WEECHAT_RC_OK

# ------------------------------------------------------------
# PUNTO DE ENTRADA
# ------------------------------------------------------------

if __name__ == "__main__":
    init_plugin()
