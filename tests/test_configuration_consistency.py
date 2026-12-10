"""Issue #13 configuration and command regressions using a mocked WeeChat."""

import pytest

from test_irc_events import plugin  # noqa: F401


@pytest.fixture
def configured(plugin):
    plugin.api.config_unset_plugin.side_effect = (
        lambda key: plugin.settings.pop(key, None)
    )
    plugin.api.buffer_get_string.return_value = "alpha"
    return plugin


def output(p):
    return "\n".join(" ".join(call.args[1].split())
                     for call in p.api.prnt.call_args_list)


def test_unconfigured_servers_never_inherit_legacy_friends(configured):
    p = configured
    p.settings["friends.list"] = "Legacy"
    for server in ("alpha", "beta"):
        assert p.module.FriendPresence(server).names == {}
        assert p.module.presence_option(server, "friends.list", "") == ""
    p.module.initialize_configuration()
    assert p.settings["friends.list"] == "Legacy"
    assert "preserved but inactive" in output(p)
    assert "-server <server>" in output(p)
    assert "friends.list.alpha" not in p.settings
    assert "friends.list.beta" not in p.settings


def test_friend_edits_are_isolated_persistent_and_case_aware(configured):
    p = configured
    p.settings.update({"friends.list": "Legacy",
                       "friends.list.alpha": "Friend,[Nick^",
                       "friends.list.beta": "Friend"})
    alpha = p.module.FriendPresence("alpha")
    beta = p.module.FriendPresence("beta")
    p.module.presence_servers.update(alpha=alpha, beta=beta)
    beta.observe("Friend", "online")
    p.module.friend_command("buffer", "del {nick^")
    assert p.settings["friends.list.alpha"] == "Friend"
    p.module.friend_command("buffer", "add New")
    assert p.settings["friends.list.alpha"] == "Friend,New"
    assert p.settings["friends.list.beta"] == "Friend"
    assert beta.states == {"friend": "online"}
    p.module.friend_command("buffer", "del FRIEND -server beta")
    assert p.settings["friends.list.beta"] == ""
    assert alpha.names == {"friend": "Friend", "new": "New"}
    assert beta.names == {}
    assert p.settings["friends.list"] == "Legacy"
    # Recreating a tracker reads only its persisted server configuration.
    assert p.module.FriendPresence("alpha").names == alpha.names
    p.settings.pop("friends.list.alpha")
    alpha.refresh()
    assert alpha.names == {}


def test_adding_to_unconfigured_server_starts_with_only_new_friend(configured):
    p = configured
    p.settings.update({"friends.list": "Legacy",
                       "friends.list.alpha": "Existing"})
    p.module.friend_command("buffer", "add New -server beta")
    assert p.settings["friends.list.beta"] == "New"
    assert p.settings["friends.list.alpha"] == "Existing"
    assert p.settings["friends.list"] == "Legacy"
    p.module.friend_command("buffer", "del New -server beta")
    assert p.settings["friends.list.beta"] == ""
    assert p.module.FriendPresence("beta").names == {}


@pytest.mark.parametrize("command", ["add New", "del Friend", "list", "status"])
def test_friend_commands_outside_irc_require_server(configured, command):
    p = configured
    p.settings["friends.list"] = "Friend"
    p.api.buffer_get_string.return_value = ""
    before = dict(p.settings)
    p.module.cmd_alert("", "core", "friend " + command)
    assert p.settings == before
    assert "No IRC server context; use -server <server>" in output(p)
    p.api.prnt.reset_mock()
    p.module.cmd_alert("", "core", "friend " + command + " -server beta")
    assert "No IRC server context" not in output(p)
    assert p.settings["friends.list"] == "Friend"
    assert "friends.list.alpha" not in p.settings


@pytest.mark.parametrize("server,nick", [("alpha", "MyNick"),
                                         ("beta", "OtherNick")])
def test_status_uses_buffer_server_and_live_settings(configured, server, nick):
    p = configured
    p.api.buffer_get_string.return_value = server
    p.settings.update({"friends.list": "Legacy",
                       "friends.list.alpha": "AlphaFriend",
                       "friends.list.beta": "BetaFriend",
                       "debug": "on", "notify.pv": "off",
                       "sound.pv": "/tmp/private.oga"})
    p.module.cmd_alert("", "buffer", "debug on")
    p.api.prnt.reset_mock()
    p.module.cmd_alert("", "buffer", "")
    text = output(p)
    assert f"Network: {server}" in text
    assert f"Nickname: {nick}" in text
    assert "Tracked friends: 1" in text
    assert p.settings["friends.list." + server] not in text
    assert "Legacy" not in text
    assert "FocusedNick" not in text
    for label in ("Private messages: off", "Mentions:", "Notices:",
                  "Friend online:", "Friend offline:", "Sound:",
                  "Primary method:", "Focus suppression:", "Anti-spam:",
                  "Do not disturb: off", "Privacy: off", "Debug: on"):
        assert label in text
    assert "/tmp/private.oga" not in text
    assert "method.fallback" not in text


def test_status_outside_irc_does_not_request_nickname(configured):
    p = configured
    p.api.buffer_get_string.return_value = ""
    p.api.info_get.reset_mock()
    p.module.cmd_alert("", "core", "")
    assert "no IRC server context" in output(p)
    assert "Nickname:" not in output(p)
    assert not any(call.args[0] == "irc_nick"
                   for call in p.api.info_get.call_args_list)


def test_status_disconnected_server_has_explicit_nickname_placeholder(configured):
    p = configured
    p.nicks["alpha"] = ""
    p.module.cmd_alert("", "buffer", "")
    assert "Nickname: unavailable (disconnected)" in output(p)
    assert "Tracked friends: 0" in output(p)


@pytest.mark.parametrize("legacy", ["on", "off", " OFF "])
def test_private_option_migrates_before_defaults(configured, legacy):
    p = configured
    p.settings.pop("notify.pv")
    p.settings["notify.private"] = legacy
    p.module.initialize_configuration()
    assert p.settings["notify.pv"] == legacy.strip().lower()
    assert "notify.private" not in p.settings


@pytest.mark.parametrize("explicit", ["on", "off", "", "custom"])
def test_private_migration_never_overwrites_explicit_value(configured, explicit):
    p = configured
    p.settings.update({"notify.private": "off", "notify.pv": explicit})
    p.module.initialize_configuration()
    assert p.settings["notify.pv"] == explicit
    assert "notify.private" not in p.settings


def test_invalid_legacy_private_value_is_preserved(configured):
    p = configured
    p.settings.pop("notify.pv")
    p.settings["notify.private"] = "custom"
    p.module.initialize_configuration()
    assert p.settings["notify.private"] == "custom"
    assert p.settings["notify.pv"] == "on"


def test_cleanup_and_repeated_initialization_preserve_valid_and_unknown_keys(configured):
    p = configured
    preserved = {"friends.list": "Legacy", "friends.list.alpha": "Friend",
                 "friends.list.beta": "", "notify.quit": "on",
                 "sound.pv": "/tmp/event.oga", "presence.method.beta": "ison",
                 "keywords.custom": "keep", "notify.custom": "keep",
                 "user.option": "keep"}
    p.settings.update(preserved)
    for key in ("notify.keyword", "keywords.list", "sound.keyword"):
        p.settings[key] = "obsolete"
    p.module.init_plugin()
    for key, value in preserved.items():
        assert p.settings[key] == value
    for key in ("notify.keyword", "keywords.list", "sound.keyword"):
        assert key not in p.settings
    snapshot = dict(p.settings)
    p.api.config_set_plugin.reset_mock()
    p.api.config_unset_plugin.reset_mock()
    p.module.initialize_configuration()
    assert p.settings == snapshot
    p.api.config_set_plugin.assert_not_called()
    p.api.config_unset_plugin.assert_not_called()


@pytest.mark.parametrize("command", ["", "dnd status"])
def test_dnd_deadline_is_human_readable(configured, monkeypatch, command):
    p = configured
    monkeypatch.setattr(p.module.time, "time", lambda: 1900000000)
    p.settings.update({"dnd.enabled": "on", "dnd.until": "2000000000"})
    p.module.cmd_alert("", "buffer", command)
    expected = p.module.time.strftime(
        "%Y-%m-%d %H:%M:%S %Z", p.module.time.localtime(2000000000)
    )
    assert f"Do not disturb: on (until {expected})" in output(p)
    assert "2000000000" not in output(p)


@pytest.mark.parametrize("deadline,expected", [
    ("0", "on (indefinite)"),
    ("bad", "on (indefinite; invalid expiration setting)"),
    ("1", "off"),
])
def test_dnd_indefinite_invalid_and_expired_status(configured, deadline, expected):
    p = configured
    p.settings.update({"dnd.enabled": "on", "dnd.until": deadline})
    assert p.module.dnd_status() == expected


def test_command_and_native_help_share_supported_commands(configured):
    p = configured
    p.module.cmd_alert("", "buffer", "help")
    native_help = p.api.hook_command.call_args.args[3]
    assert output(p).split() == native_help.split()
    for fragment in ("friend list|status [-server <server>]", "dnd on|off|",
                     "privacy on|off|status", "sound.<event>", "channel clear"):
        assert fragment in native_help
    assert "keyword" not in native_help


def test_documented_channel_clear_and_soundfile_spaces(configured):
    p = configured
    p.module.monitored_channels.add("#room")
    p.module.cmd_alert("", "buffer", "channel clear")
    assert not p.module.monitored_channels
    assert p.settings["filters.channels"] == ""
    p.module.cmd_alert("", "buffer", "soundfile /tmp/my sound.oga")
    assert p.settings["sound.file"] == "/tmp/my sound.oga"
    p.module.cmd_alert("", "buffer", "soundfile clear")
    assert p.settings["sound.file"] == ""


@pytest.mark.parametrize("explicit", [False, True])
def test_friend_command_preserves_edits_and_server_selection(
        configured, explicit):
    p = configured
    p.settings["friends.list.alpha"] = "Existing"
    p.api.buffer_get_string.return_value = "" if explicit else "beta"
    suffix = " -server beta" if explicit else ""
    p.module.cmd_alert("", "buffer", f"friend add New{suffix}")
    assert p.settings["friends.list.beta"] == "New"
    p.module.cmd_alert("", "buffer", f"friend del NEW{suffix}")
    assert p.settings["friends.list.beta"] == ""
    assert p.settings["friends.list.alpha"] == "Existing"


@pytest.mark.parametrize("action", ["list", "status"])
def test_friend_commands_show_presence_without_network_work(
        configured, action):
    p = configured
    p.settings["friends.list.alpha"] = "Here,Away,Unseen"
    tracker = p.module.FriendPresence("alpha")
    tracker.states.update(here="online", away="offline")
    p.module.presence_servers["alpha"] = tracker
    p.api.hook_signal_send.reset_mock()
    p.api.config_set_plugin.reset_mock()
    p.module.cmd_alert("", "buffer", f"friend {action}")
    text = output(p)
    for fragment in ("👥 FRIENDS — alpha", "Here Online", "Away Offline",
                     "Unseen Unknown", "Total: 3", "Online: 1",
                     "Offline: 1", "Unknown: 1"):
        assert fragment in text
    p.api.hook_signal_send.assert_not_called()
    p.api.config_set_plugin.assert_not_called()
    assert tracker.states == {"here": "online", "away": "offline",
                              "unseen": "unknown"}


def test_empty_friend_display_and_missing_context(configured):
    p = configured
    p.settings["friends.list"] = "Legacy"
    p.module.cmd_alert("", "buffer", "friend list")
    assert "No friends configured for this server." in output(p)
    for label in ("Total", "Online", "Offline", "Unknown"):
        assert f"{label}: 0" in output(p)
    assert "Legacy" not in output(p)
    p.api.buffer_get_string.return_value = ""
    p.api.prnt.reset_mock()
    p.module.cmd_alert("", "core", "friend status")
    assert "No IRC server context; use -server <server>" in output(p)


def test_config_contains_supported_settings_only_and_current_server(
        configured):
    p = configured
    p.settings.update({"method.fallback": "log", "sound.file": "/tmp/global.oga",
                       "sound.pv": "/tmp/private.oga", "filters.channels": "#room",
                       "friends.list.alpha": "AlphaFriend",
                       "friends.list.beta": "OtherServerFriend",
                       "presence.method.alpha": "ison",
                       "presence.poll_interval.alpha": "15",
                       "unknown.password": "must-not-display"})
    before = dict(p.settings)
    p.api.config_get.reset_mock()
    p.module.cmd_alert("", "buffer", "config")
    text = output(p)
    for key in p.module.OPTIONS:
        assert key + ":" not in text
    for value in ("Default sound: global.oga", "Private messages: private.oga",
                  "Monitored channels: #room", "Tracked friends: 1",
                  "Server: alpha", "Server method: ISON",
                  "Server interval: 15 seconds", "Fallback method: log"):
        assert value in text
    assert "/tmp/" not in text
    assert "OtherServerFriend" not in text
    assert "unknown.password" not in text
    assert "must-not-display" not in text
    assert p.settings == before
    allowed = set(p.module.OPTIONS) | {
        "friends.list.alpha", "presence.method.alpha", "presence.poll_interval.alpha"
    }
    prefix = "plugins.var.python.surtr_alert."
    assert all(call.args[0] in {prefix + key for key in allowed}
               for call in p.api.config_get.call_args_list)


def test_config_marks_inheritance_and_handles_non_irc_buffers(configured):
    p = configured
    p.module.cmd_alert("", "buffer", "config")
    assert "Server method: Automatic (global)" in output(p)
    assert "Server interval: 30 seconds (global)" in output(p)
    assert "Tracked friends: 0" in output(p)
    p.api.prnt.reset_mock()
    p.api.buffer_get_string.return_value = ""
    p.module.cmd_alert("", "core", "config")
    assert "Select an IRC buffer" in output(p)
    assert "friends.list.alpha" not in output(p)
    assert "Private messages: Default" in output(p)


def test_native_colors_are_scoped_and_used_for_states(configured):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    for value, color in (("on", "green"), ("online", "green"),
                         ("off", "red"), ("offline", "red"),
                         ("unknown", "yellow")):
        assert p.module.ui_state(value) == f"<{color}>{value}<reset>"
    assert p.module.ui_heading("SERVER") == "<bold>🌐 SERVER<reset>"
    p.settings["friends.list.alpha"] = "Here,Away,Unseen"
    tracker = p.module.FriendPresence("alpha")
    tracker.states.update(here="online", away="offline")
    p.module.presence_servers["alpha"] = tracker
    p.module.cmd_alert("", "buffer", "friend status")
    raw = "\n".join(call.args[1] for call in p.api.prnt.call_args_list)
    for color, state in (("green", "online"), ("red", "offline"),
                         ("yellow", "unknown")):
        assert f"<{color}>●<reset>" in raw
        assert f"<{color}>{state.capitalize()}<reset>" in raw
    assert "\x1b" not in raw
    assert all(call.args[0] in {"bold", "cyan", "green", "red", "yellow", "reset"}
               for call in p.api.color.call_args_list)


def test_command_errors_and_context_warnings_have_native_colors(
        configured):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    p.module.cmd_alert("", "buffer", "friend add New -server missing")
    assert p.api.prnt.call_args.args[1].startswith("<red>")
    assert p.api.prnt.call_args.args[1].endswith("<reset>")
    p.api.buffer_get_string.return_value = ""
    p.module.cmd_alert("", "core", "friend list")
    assert p.api.prnt.call_args.args[1].startswith("<yellow>")
    assert p.api.prnt.call_args.args[1].endswith("<reset>")


def test_summary_sections_and_effective_defaults(configured):
    p = configured
    p.settings.update({"notification.timeout": "invalid",
                       "antispam.cooldown": "invalid", "notify.pv": "invalid"})
    p.module.cmd_alert("", "buffer", "")
    text = output(p)
    headings = ["SERVER", "NOTIFICATIONS", "DELIVERY", "SMART SETTINGS"]
    positions = [text.index(heading) for heading in headings]
    assert positions == sorted(positions)
    assert "Timeout: 5000 ms" in text
    assert "Cooldown: 5 seconds" in text
    assert "Private messages: off" in text
    assert "sound.cmd" not in text
    assert "focus.window_title" not in text


def test_help_categories_and_config_are_shared(configured):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    p.module.init_plugin()
    native_help = p.api.hook_command.call_args.args[3]
    p.api.prnt.reset_mock()
    p.module.cmd_alert("", "buffer", "help")
    assert output(p).split() == native_help.split()
    for heading in ("📖 COMMANDS", "🔔 NOTIFICATIONS", "👥 FRIENDS",
                    "🔊 SOUND", "🔎 FILTERS", "🔒 PRIVACY", "🐛 DEBUGGING"):
        assert f"<bold>{heading}<reset>" in native_help
    assert "/alert config" in native_help
    assert f"SURTR ALERT {p.module.SCRIPT_VERSION}" in native_help
    assert "/set plugins.var.python.surtr_alert.sound.pv" in native_help


def test_long_nickname_and_sound_filename_use_bounded_padding(
        configured):
    p = configured
    nick = "Long" * 12
    p.settings["friends.list.alpha"] = nick
    p.module.cmd_alert("", "buffer", "friend list")
    rows = [call.args[1] for call in p.api.prnt.call_args_list]
    index = next(i for i, row in enumerate(rows) if row.strip() == f"● {nick}")
    assert rows[index + 1].strip() == "Unknown"
    p.settings["sound.pv"] = "/tmp/" + "long path " * 8 + "sound.oga"
    p.api.prnt.reset_mock()
    p.module.cmd_alert("", "buffer", "config")
    assert p.settings["sound.pv"].rsplit("/", 1)[-1] in output(p)
    assert "/tmp/" not in output(p)
    assert not any(" " * 20 in call.args[1] for call in p.api.prnt.call_args_list)


@pytest.mark.parametrize("action", ["add New", "del Existing", "list", "status"])
def test_removed_command_is_rejected_without_touching_friends(configured, action):
    p = configured
    # The obsolete spelling is used only as rejected input in this regression.
    removed_command = "amigo"
    p.settings.update({"friends.list": "Legacy",
                       "friends.list.alpha": "Existing",
                       "friends.list.beta": "Other"})
    before = dict(p.settings)
    p.api.config_set_plugin.reset_mock()
    p.api.hook_signal_send.reset_mock()
    p.module.cmd_alert("", "buffer", f"{removed_command} {action} -server beta")
    assert "Unknown command" in output(p)
    assert p.settings == before
    p.api.config_set_plugin.assert_not_called()
    p.api.hook_signal_send.assert_not_called()
    registration = p.api.hook_command.call_args.args
    assert all(removed_command not in text for text in registration[2:5])


@pytest.mark.parametrize("command", ["", "config", "help"])
def test_branded_headers_use_current_version_and_reset(configured, command):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    p.module.cmd_alert("", "buffer", command)
    first = p.api.prnt.call_args_list[0].args[1]
    assert first == f"<bold>🔔 SURTR ALERT {p.module.SCRIPT_VERSION}<reset>"


def test_config_groups_friendly_defaults_and_duration_units(configured):
    p = configured
    p.settings.update({"notification.timeout": "90500",
                       "antispam.cooldown": "3600",
                       "presence.poll_interval.alpha": "120",
                       "sound.cmd": "paplay /private/location/audio.oga"})
    p.module.cmd_alert("", "buffer", "config")
    text = output(p)
    headings = ["NOTIFICATIONS", "DELIVERY", "SOUND", "FILTERS",
                "SMART SETTINGS", "FRIENDS"]
    positions = [text.index(heading) for heading in headings]
    assert positions == sorted(positions)
    for expected in ("CONFIGURATION — Global settings", "Default sound: Automatic",
                     "Private messages: Default", "Monitored channels: All channels",
                     "Timeout: 1 minute 30 seconds 500 milliseconds",
                     "Cooldown: 1 hour", "Server interval: 2 minutes",
                     "Player: Custom command (see /set)",
                     "Raw settings: /set plugins.var.python.surtr_alert.*"):
        assert expected in text
    assert "/private/location" not in text
    assert "(empty)" not in text
    assert "(unset)" not in text
    assert not any(not call.args[1] for call in p.api.prnt.call_args_list)


@pytest.mark.parametrize("milliseconds,expected", [
    (1, "1 millisecond"), (1000, "1 second"), (5000, "5 seconds"),
    (60000, "1 minute"), (7200000, "2 hours"),
])
def test_display_duration_units(configured, milliseconds, expected):
    assert configured.module.ui_duration(milliseconds) == expected


def test_config_preserves_full_sound_paths_and_settings(configured):
    p = configured
    sound_keys = ("sound.file", "sound.pv", "sound.mention", "sound.notice",
                  "sound.join", "sound.quit")
    for index, key in enumerate(sound_keys):
        p.settings[key] = f"/private/sounds/track {index}.oga"
    before = dict(p.settings)
    p.module.cmd_alert("", "buffer", "config")
    text = output(p)
    for index in range(len(sound_keys)):
        assert f"track {index}.oga" in text
    assert "/private/sounds" not in text
    assert p.settings == before


@pytest.mark.parametrize("player", ["paplay", "aplay", "canberra-gtk-play", None])
def test_startup_banner_uses_detected_player_and_current_version(
        configured, monkeypatch, player):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    monkeypatch.setattr(p.module, "SCRIPT_VERSION", "test-version")
    p.module.detect_sound_system.return_value = player
    p.module.detect_sound_system.reset_mock()
    p.module.init_plugin()
    rows = [call.args[1] for call in p.api.prnt.call_args_list]
    separator = "<cyan>" + "━" * 30 + "<reset>"
    assert rows[-7:] == [
        "<bold>🔔 SURTR ALERT test-version<reset>",
        separator,
        "<green>✓ Successfully loaded<reset>",
        f"🔊 Audio player: {player or 'None detected'}",
        "📖 Commands: /alert help",
        "🩺 Diagnostics: /alert doctor",
        separator,
    ]
    p.module.detect_sound_system.assert_called_once_with()


@pytest.mark.parametrize("action", ["list", "status"])
def test_friend_dots_preserve_foreground_alignment_and_counts(configured, action):
    p = configured
    p.api.color.side_effect = lambda name: f"<{name}>"
    p.settings["friends.list.alpha"] = "Here,Away,Unseen"
    tracker = p.module.FriendPresence("alpha")
    tracker.states.update(here="online", away="offline")
    p.module.presence_servers["alpha"] = tracker
    p.module.cmd_alert("", "buffer", f"friend {action}")
    rows = [call.args[1] for call in p.api.prnt.call_args_list]
    for nick, color, state in (("Away", "red", "Offline"),
                               ("Here", "green", "Online"),
                               ("Unseen", "yellow", "Unknown")):
        assert (f"<{color}>●<reset> {nick:<6}  "
                f"<{color}>{state}<reset>") in rows
    assert sum("●" in row for row in rows) == 3
    assert "Total: 3" in output(p)
    for label, color in (("Online", "green"), ("Offline", "red"),
                         ("Unknown", "yellow")):
        assert f"{label}: <{color}>1<reset>" in output(p)


@pytest.mark.parametrize("command,icon,text", [
    ("friend add New", "👥", "Friends updated: alpha"),
    ("ignore add Noisy", "🔎", "Ignored nickname added: noisy"),
    ("channel clear", "🔎", "All channel filters cleared"),
    ("method terminal", "📡", "Primary method: terminal"),
    ("soundfile clear", "🔊", "Sound file: (automatic)"),
    ("sound off", "🔊", "Sound: off"),
    ("off", "🔔", "Notifications: off"),
    ("privacy on", "🔒", "Privacy: on"),
    ("dnd on", "🌙", "Do not disturb: on (indefinite)"),
    ("debug on", "🐛", "Debug: on"),
])
def test_command_confirmations_have_meaningful_icons(
        configured, command, icon, text):
    configured.module.cmd_alert("", "buffer", command)
    assert f"{icon} {text}" in output(configured)


@pytest.mark.parametrize("status,title,urgency,event", [
    ("online", "🟢 Friend online", "normal", "join"),
    ("offline", "🔴 Friend offline", "low", "quit"),
])
def test_friend_notification_titles_have_presence_icons(
        configured, status, title, urgency, event):
    p = configured
    p.settings.update({"friends.list.alpha": "Friend", "notify.quit": "on"})
    tracker = p.module.FriendPresence("alpha")
    tracker.states["friend"] = "offline" if status == "online" else "online"
    tracker.observe("Friend", status)
    p.module.send_notification.assert_called_once_with(
        title, f"Friend is {status} on alpha", urgency,
        event_type=event, sender="friend",
    )


def test_delivery_test_title_has_brand_icon(configured):
    p = configured
    p.module.cmd_alert("", "buffer", "test")
    p.module.send_notification.assert_called_once_with(
        "🔔 Surtr Alert test", "Notification delivery test", "normal",
    )
