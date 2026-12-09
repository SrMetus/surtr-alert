"""Issue #9 regressions; no real network, processes, or WeeChat instance."""

import pytest

from test_irc_events import plugin  # noqa: F401
from test_smart_notifications import smart, focused  # noqa: F401
from test_notification_delivery import delivery  # noqa: F401


@pytest.fixture
def presence(plugin, monkeypatch):
    p = plugin
    p.support = {"alpha": {"CASEMAPPING": "rfc1459", "MONITOR": "100"},
                 "beta": {"CASEMAPPING": "ascii"}}
    original = p.api.info_get.side_effect

    def info(name, arguments):
        if name in ("irc_server_isupport", "irc_server_isupport_value"):
            server, key = arguments.split(",")
            values = p.support.get(server, {})
            if name == "irc_server_isupport":
                return "1" if key in values else "0"
            return values.get(key, "")
        return original(name, arguments)

    p.api.info_get.side_effect = info
    p.api.buffer_get_string.return_value = "alpha"
    p.api.infolist_get.return_value = ""
    p.now = 100.0
    monkeypatch.setattr(p.module.time, "monotonic", lambda: p.now)
    p.settings["friends.list.alpha"] = "Friend,Other"
    p.settings["friends.list.beta"] = "Friend,Other"
    p.settings["notify.quit"] = "on"
    p.api.info_get_hashtable.side_effect = parse_fixture
    p.module.presence_connection_cb("", "irc_server_connected", "alpha")
    return p


def parse_fixture(name, arguments):
    """Model documented parser fields for the wire fixtures below."""
    assert name == "irc_message_parse"
    raw = arguments["message"]
    if raw.startswith("@"):
        raw = raw.split(" ", 1)[1]
    prefix, command, *tail = raw.split(" ", 2)
    return {"command": command, "nick": prefix[1:].split("!", 1)[0],
            "arguments": tail[0] if tail else ""}


def tracker(p, server="alpha"):
    return p.module.presence_servers[server]


def numeric(p, code, body, server="alpha"):
    nick = p.nicks[server]
    signal = f"{server},irc_in_{code}"
    raw = f":irc.example {code} {nick} :{body}"
    assert p.module.presence_signal_cb("", signal, raw) == 0


def reply(p, output, error="", token=None, server="alpha"):
    token = token or tracker(p, server).pending
    assert p.module.presence_reply_cb("", "unused", {
        "signal": token, "server": server, "error": error, "output": output,
    }) == 0


def poll(p, online="", server="alpha"):
    current = tracker(p, server)
    current.request("ison", list(current.names.values()))
    reply(p, f":irc.example 303 {p.nicks[server]} :{online}", server=server)


def event(p, command, nick="Friend", arguments=""):
    assert p.module.presence_signal_cb(
        "", f"alpha,irc_in_{command}", f":{nick}!u@h {command} {arguments}"
    ) == 0


def test_monitor_transitions_and_hostmasks(presence):
    p = presence
    numeric(p, "730", "Friend!user@host,Other!u@h")
    p.module.send_notification.assert_not_called()
    numeric(p, "731", "Friend,Other")
    assert tracker(p).states["friend"] == "online"
    poll(p, "Other")
    assert tracker(p).states["friend"] == "offline"
    assert p.module.send_notification.call_count == 1
    numeric(p, "730", "Friend!u@host")
    numeric(p, "730", "FRIEND!u@host")
    assert p.module.send_notification.call_count == 2


def test_false_monitor_offline_is_confirmed_by_ison(presence):
    p = presence
    numeric(p, "730", "Friend")
    numeric(p, "731", "Friend")
    poll(p, "Friend")
    assert tracker(p).states["friend"] == "online"
    p.module.send_notification.assert_not_called()


def test_ison_transitions_initial_silence_and_unknown(presence):
    p = presence
    p.settings["presence.method.alpha"] = "ison"
    tracker(p).refresh()
    assert tracker(p).states["friend"] == "unknown"
    poll(p)
    p.module.send_notification.assert_not_called()
    poll(p, "Friend Other")
    assert p.module.send_notification.call_count == 2
    poll(p, "Other")
    assert p.module.send_notification.call_count == 3
    numeric(p, "730", "Friend")
    assert tracker(p).states["friend"] == "offline"


def test_reconnect_and_reload_reset_baseline_and_ignore_old_reply(presence):
    p = presence
    poll(p, "Friend")
    tracker(p).request("ison", ["Friend"])
    old_token = tracker(p).pending
    p.module.presence_connection_cb("", "irc_server_disconnected", "alpha")
    p.module.presence_connection_cb("", "irc_server_connected", "alpha")
    reply(p, ":irc.example 303 MyNick :", token=old_token)
    assert tracker(p).states["friend"] == "unknown"
    poll(p)
    p.settings["presence.method"] = "ison"
    p.module.presence_servers.clear()  # A new import has no presence snapshots.
    p.module.presence_requests.clear()
    p.api.infolist_get.return_value = "0x1"
    p.api.infolist_next.side_effect = [1, 0]
    p.api.infolist_string.return_value = "alpha"
    p.api.infolist_integer.return_value = 1
    p.module.presence_timer_cb("", 0)
    reply(p, ":irc.example 303 MyNick :Friend")
    p.module.send_notification.assert_not_called()
    p.api.infolist_free.assert_called_once_with("0x1")


def test_server_lists_methods_and_casemapping_are_independent(presence):
    p = presence
    p.settings["friends.list.alpha"] = "Friend,[Nick^"
    p.settings["friends.list.beta"] = "Other,[Nick^"
    p.settings["presence.method.beta"] = "ison"
    tracker(p).refresh()
    p.module.presence_connection_cb("", "irc_server_connected", "beta")
    assert tracker(p).fold("[Nick^") == "{nick~"
    assert tracker(p, "beta").fold("[Nick^") == "[nick^"
    poll(p, "Friend")
    poll(p, "Other", "beta")
    assert "other" not in tracker(p).names
    assert "friend" not in tracker(p, "beta").names
    assert tracker(p, "beta").method == "ison"
    p.support["alpha"]["CASEMAPPING"] = "strict-rfc1459"
    tracker(p).refresh()
    assert tracker(p).fold("[Nick^") == "{nick^"
    assert set(tracker(p).states.values()) == {"unknown"}


def test_monitor_list_multiline_limit_and_shared_entries(presence):
    p = presence
    p.support["alpha"]["MONITOR"] = "3"
    tracker(p).request("monitor")
    reply(p, ":irc.example 732 MyNick :Existing\n"
             ":irc.example 732 MyNick :Other\n"
             ":irc.example 733 MyNick :End of MONITOR list")
    commands = [call.args[2] for call in p.api.hook_signal_send.call_args_list]
    assert commands[-1].endswith("/quote MONITOR + Friend")
    assert all("MONITOR C" not in command and "MONITOR -" not in command for command in commands)
    assert set(tracker(p).states.values()) == {"unknown"}
    p.api.hook_signal_send.reset_mock()
    p.support["alpha"]["MONITOR"] = "1"
    tracker(p).accept_list(["Existing"])
    p.api.hook_signal_send.assert_not_called()
    numeric(p, "734", "Friend,Other")
    assert tracker(p).monitor_failed
    poll(p, "Friend")
    assert tracker(p).states["friend"] == "online"


@pytest.mark.parametrize("output,error", [
    ("", "timeout"), ("", ""),
    (":irc.example 303 MyNick", ""),
    (":irc.example 421 MyNick ISON :Unknown command", ""),
    (":irc.example 303 MyNick :Friend\n:irc.example 303 MyNick :", ""),
    (":irc.example 303 SomeoneElse :", ""),
    (":irc.example 303 MyNick :Unexpected", ""),
])
def test_errors_and_incomplete_ison_never_disconnect(presence, output, error):
    p = presence
    poll(p, "Friend")
    tracker(p).request("ison", ["Friend"])
    token = tracker(p).pending
    reply(p, output, error)
    assert tracker(p).states["friend"] == "online"
    assert tracker(p).ison_failed
    reply(p, ":irc.example 303 MyNick :", token=token)
    p.module.send_notification.assert_not_called()


def test_incomplete_monitor_list_and_watchdog(presence):
    p = presence
    tracker(p).request("monitor")
    reply(p, ":irc.example 732 MyNick :Existing")
    assert tracker(p).monitor_failed
    assert set(tracker(p).states.values()) == {"unknown"}
    tracker(p).request("ison", ["Friend"])
    p.now += 21
    tracker(p).tick(p.now)
    assert tracker(p).ison_failed
    assert tracker(p).pending is None


def test_quit_duplicates_and_poll_races(presence):
    p = presence
    poll(p, "Friend")
    tracker(p).request("ison", ["Friend"])
    event(p, "QUIT", arguments=":leaving")
    reply(p, ":irc.example 303 MyNick :Friend")
    numeric(p, "731", "Friend")
    poll(p)
    event(p, "QUIT")
    assert tracker(p).states["friend"] == "offline"
    p.module.send_notification.assert_called_once()


def test_join_and_part_have_no_presence_effect(presence):
    p = presence
    poll(p)
    for command in ("JOIN", "PART"):
        event(p, command, arguments=":#room")
    assert tracker(p).states["friend"] == "offline"
    p.module.send_notification.assert_not_called()


def test_nick_changes_track_names_not_people(presence):
    p = presence
    poll(p, "Friend")
    event(p, "NICK", arguments=":Other")
    assert tracker(p).states == {"friend": "offline", "other": "online"}
    assert p.module.send_notification.call_count == 2
    event(p, "NICK", nick="Other", arguments=":OTHER")
    assert p.module.send_notification.call_count == 2


def test_commands_preserve_other_server_and_support_empty_list(presence):
    p = presence
    p.module.friend_command("buffer", "del Friend")
    assert p.settings["friends.list.alpha"] == "Other"
    assert p.settings["friends.list.beta"] == "Friend,Other"
    p.module.friend_command("buffer", "del Other")
    assert p.settings["friends.list.alpha"] == ""
    assert tracker(p).names == {}
    p.module.friend_command("buffer", "add New -server beta")
    assert p.settings["friends.list.beta"] == "Friend,New,Other"
    p.module.friend_command("buffer", "add New")
    assert tracker(p).states == {"new": "unknown"}
    p.module.friend_command("buffer", "status")
    assert any("new unknown" in " ".join(call.args[1].split()).lower()
               for call in p.api.prnt.call_args_list)
    p.api.buffer_get_string.return_value = ""
    p.module.friend_command("", "add Global")
    assert "friends.list" not in p.settings
    assert "-server <server>" in p.api.prnt.call_args.args[1]


@pytest.mark.parametrize("arguments", [
    "add Bad;QUIT", "add Bad\r\nQUIT", "add bad,nick", "add #room",
    "add Friend -server missing", "add Friend -server alpha;QUIT",
    "add Friend -server", "add " + "N" * 65,
])
def test_invalid_commands_never_write_or_send(presence, arguments):
    p = presence
    p.api.config_set_plugin.reset_mock()
    p.api.hook_signal_send.reset_mock()
    p.module.friend_command("buffer", arguments)
    p.api.config_set_plugin.assert_not_called()
    p.api.hook_signal_send.assert_not_called()


def test_poll_batching_wire_limits_and_default_interval(presence):
    p = presence
    p.settings["presence.method"] = "ison"
    nicks = ["N" + str(index) + "x" * 60 for index in range(30)]
    p.settings["friends.list.alpha"] = ",".join(nicks)
    tracker(p).tick(p.now)
    assert tracker(p).next_poll == p.now + 30
    received = []
    while tracker(p).pending or tracker(p).queue:
        token = tracker(p).pending
        request = p.module.presence_requests[token]
        received.extend(request["nicks"])
        assert len((request["command"] + "\r\n").encode()) <= 512
        assert len(" ".join(request["nicks"]).encode()) <= 300
        reply(p, ":irc.example 303 MyNick :")
        tracker(p).tick(p.now)
    assert received == nicks
    assert set(tracker(p).states.values()) == {"offline"}


def test_external_replies_and_monitor_lists_are_not_consumed(presence):
    p = presence
    poll(p, "Friend")
    tracker(p).request("ison", ["Friend"])
    token = tracker(p).pending
    numeric(p, "303", "")
    numeric(p, "732", "SomeoneElse")
    numeric(p, "733", "End")
    reply(p, ":irc.example 303 MyNick :", token="another_script")
    assert tracker(p).pending == token
    assert tracker(p).states["friend"] == "online"
    redirection = p.api.hook_hsignal_send.call_args.args
    assert redirection[0] == "irc_redirect_command"
    assert redirection[1]["signal"] == token
    reply(p, ":irc.example 303 MyNick :Friend")
    p.module.send_notification.assert_not_called()


def test_removed_then_readded_friend_rejects_stale_poll(presence):
    p = presence
    tracker(p).request("ison", ["Friend"])
    p.module.friend_command("buffer", "del Friend")
    p.module.friend_command("buffer", "add Friend")
    reply(p, ":irc.example 303 MyNick :Friend")
    assert tracker(p).states["friend"] == "unknown"


def test_notification_options_do_not_block_state_updates(presence):
    p = presence
    poll(p)
    p.settings["notify.join"] = "off"
    poll(p, "Friend")
    p.settings["notify.quit"] = "off"
    event(p, "QUIT")
    assert tracker(p).states["friend"] == "offline"
    p.module.send_notification.assert_not_called()


def test_presence_uses_focus_and_antispam(smart):
    d = smart
    d.api.info_get.side_effect = lambda name, args: "1" if name == "irc_is_nick" else ""
    d.settings["friends.list.alpha"] = "Friend"
    d.settings["notify.quit"] = "on"
    state = d.module.FriendPresence("alpha")
    state.observe("Friend", "offline")
    state.observe("Friend", "online")
    assert state.states["friend"] == "online"
    focused(d)
    assert len(d.jobs) == 3
    d.settings["focus.suppress"] = "off"
    state.observe("Friend", "offline")
    state.observe("Friend", "online")
    count = len(d.jobs)
    state.observe("Friend", "offline")
    state.observe("Friend", "online")
    assert len(d.jobs) == count
    assert state.states["friend"] == "online"


def test_auto_uses_isupport_and_monitor_mode_requires_it(presence):
    p = presence
    tracker(p).tick(p.now)
    request = p.module.presence_requests[tracker(p).pending]
    assert request["kind"] == "monitor"
    reply(p, ":irc.example 733 MyNick :End")
    p.now += 1
    tracker(p).tick(p.now)
    assert p.module.presence_requests[tracker(p).pending]["kind"] == "ison"
    p.module.presence_connection_cb("", "irc_server_connected", "beta")
    tracker(p, "beta").tick(p.now)
    token = tracker(p, "beta").pending
    assert p.module.presence_requests[token]["kind"] == "ison"
    reply(p, ":irc.example 303 OtherNick :", server="beta")
    p.settings["presence.method.beta"] = "monitor"
    tracker(p, "beta").tick(p.now)
    assert tracker(p, "beta").pending is None
    assert set(tracker(p, "beta").states.values()) == {"unknown"}


@pytest.mark.parametrize("value,expected", [
    ("1", 1), ("60", 60), ("0", 30), ("-1", 30), ("bad", 30),
])
def test_per_server_poll_interval(presence, value, expected):
    p = presence
    p.settings["presence.poll_interval.alpha"] = value
    assert p.module.presence_interval("alpha") == expected
    assert p.module.presence_interval("beta") == 30


def test_short_poll_interval_does_not_starve_ison(presence):
    p = presence
    p.settings["presence.poll_interval"] = "1"
    tracker(p).tick(p.now)
    reply(p, ":irc.example 733 MyNick :End")
    p.now += 1
    tracker(p).tick(p.now)
    assert p.module.presence_requests[tracker(p).pending]["kind"] == "ison"


def test_reconnect_clears_waiting_presence_notifications(presence):
    p = presence
    p.module.focus_pending = {"events": [
        (("alpha", "friend", "join"), "Title", "Body", "normal"),
        (("alpha", "friend", "pv"), "Title", "Body", "normal"),
    ]}
    p.module.cooldown_cache[("alpha", "friend", "quit")] = p.now
    p.module.presence_connection_cb("", "irc_server_disconnected", "alpha")
    assert len(p.module.focus_pending["events"]) == 1
    assert p.module.focus_pending["events"][0][0][2] == "pv"
    assert not p.module.cooldown_cache
