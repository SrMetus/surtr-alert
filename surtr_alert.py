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
import subprocess
import os
import re
import time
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

def detect_sound_system():
    """Detecta qué sistema de sonido está disponible."""
    # Probar PulseAudio
    try:
        subprocess.run(["paplay", "--version"], capture_output=True, timeout=1)
        return "paplay"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    # Probar aplay (ALSA)
    try:
        subprocess.run(["aplay", "--version"], capture_output=True, timeout=1)
        return "aplay"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    # Probar canberra (sistema de sonido XDG)
    try:
        subprocess.run(["canberra-gtk-play", "--version"], capture_output=True, timeout=1)
        return "canberra"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    
    return None

def get_sound_command():
    """Devuelve el comando de sonido apropiado."""
    sound_cmd = get_config("sound.cmd", "")
    if sound_cmd:
        return sound_cmd

    # Sonido personalizado opcional
    sound_file = get_config("sound.file", "").strip()
    if sound_file:
        sound_file = os.path.expanduser(sound_file)
        if os.path.exists(sound_file):
            if subprocess.run(
                ["which", "ffplay"],
                capture_output=True
            ).returncode == 0:
                return (
                    f'ffplay -nodisp -autoexit '
                    f'-loglevel quiet "{sound_file}"'
                )

            if subprocess.run(
                ["which", "paplay"],
                capture_output=True
            ).returncode == 0:
                return f'paplay "{sound_file}"'
        else:
            debug_log(f"Archivo de sonido no encontrado: {sound_file}")

    # Auto-detectar
    system = detect_sound_system()
    
    if system == "paplay":
        sound_file = "/usr/share/sounds/freedesktop/stereo/message.oga"
        if os.path.exists(sound_file):
            return f"paplay {sound_file}"
        # Fallback a un sonido genérico
        return "paplay /usr/share/sounds/freedesktop/stereo/complete.oga"
    
    elif system == "aplay":
        sound_file = "/usr/share/sounds/alsa/Noise.wav"
        if os.path.exists(sound_file):
            return f"aplay {sound_file}"
        return "aplay /dev/null 2>/dev/null || true"
    
    elif system == "canberra":
        return "canberra-gtk-play -i message -d weechat"
    
    return ""

# ------------------------------------------------------------
# NOTIFICACIONES
# ------------------------------------------------------------

def play_notification_sound():
    """Reproduce un sonido de notificación."""
    sound_enabled = get_config("sound.enabled", "on") == "on"
    if not sound_enabled:
        return
    
    cmd = get_sound_command()
    if not cmd:
        return
    
    try:
        subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        debug_log(f"Error al reproducir sonido: {e}")

def send_notification(title, message, urgency="normal"):
    """
    Envía una notificación usando el método configurado.
    urgency: low, normal, critical
    """
    primary = get_config("method.primary", "notify-send")
    debug_log(
        f"Enviando notificación: "
        f"metodo={primary} "
        f"titulo={title}"
    )
    fallback = get_config("method.fallback", "terminal")

    methods = [primary]
    if primary != fallback:
        methods.append(fallback)
    
    sent = False
    
    for method in methods:
        try:
            if method == "terminal":
                weechat.prnt("", f"🔔 {title}: {message}")
                sent = True
            
            elif method == "notify-send":
                # Verificar que notify-send existe
                if subprocess.run(["which", "notify-send"], capture_output=True).returncode == 0:
                    subprocess.run(
                        ["notify-send", "-u", urgency, "-a", "WeeChat", title, message],
                        timeout=2,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                    sent = True
            
            elif method == "zenity":
                if subprocess.run(["which", "zenity"], capture_output=True).returncode == 0:
                    subprocess.run(
                        ["zenity", "--info", "--title", title, "--text", message],
                        timeout=2,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL
                    )
                    sent = True
            
            elif method == "log":
                # Escribir en un archivo de log
                log_dir = Path.home() / ".weechat" / "logs"
                log_dir.mkdir(exist_ok=True)
                log_file = log_dir / "surtr_alert.log"
                with open(log_file, "a") as f:
                    f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{title}] {message}\n")
                sent = True
        
        except Exception as e:
            debug_log(f"Error con método {method}: {e}")
            continue
        
        if sent:
            break
        debug_log("Reproduciendo sonido")
    # Reproducir sonido después de la notificación
    play_notification_sound()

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
            urgency = "critical" if "@" in message else "normal"
        else:
            # Only messages addressed to this server's nick are private.
            if (not nick or target.lower() != nick.lower()
                    or get_config("notify.pv", "on") != "on"):
                return weechat.WEECHAT_RC_OK
            title = "💬 Mensaje privado"
            urgency = "critical"

        send_notification(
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
        send_notification(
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
            send_notification(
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
            send_notification(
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
            "critical"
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
