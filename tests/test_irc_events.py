"""Focused issue #3 regressions with a mocked WeeChat API."""

import fnmatch
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def plugin(monkeypatch):
    api = Mock()
    api.color.return_value = ""
    api.WEECHAT_RC_OK = 0
    api.WEECHAT_RC_ERROR = 1
    settings = {}
    nicks = {"alpha": "MyNick", "beta": "OtherNick", "": "FocusedNick"}

    def info_get(name, arguments):
        if name == "irc_nick":
            return nicks.get(arguments, "")
        if name == "irc_is_channel":
            server, target = arguments.split(",", 1)
            prefixes = "#&" if server == "alpha" else "#&+!"
            return "1" if target.startswith(tuple(prefixes)) else "0"
        if name == "irc_ptr_server":
            return "0x1" if arguments in nicks and arguments else ""
        if name == "irc_is_nick":
            return "1"
        if name in ("irc_server_isupport", "irc_server_isupport_value"):
            return ""
        raise AssertionError(f"Unexpected info request: {name}")

    api.info_get.side_effect = info_get
    api.config_get.side_effect = lambda key: (
        key if key.removeprefix("plugins.var.python.surtr_alert.") in settings else ""
    )
    api.config_string.side_effect = lambda key: settings[
        key.removeprefix("plugins.var.python.surtr_alert.")
    ]
    api.config_is_set_plugin.side_effect = lambda key: key in settings
    api.config_set_plugin.side_effect = settings.__setitem__
    api.register.return_value = 1
    monkeypatch.setitem(sys.modules, "weechat", api)
    source = Path(__file__).resolve().parents[1] / "surtr_alert.py"
    spec = importlib.util.spec_from_file_location("surtr_alert_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    settings.update(module.OPTIONS)
    # These tests isolate IRC routing; smart filtering has its own suite.
    settings["focus.suppress"] = "off"
    settings["antispam.enabled"] = "off"
    monkeypatch.setattr(module, "detect_sound_system", Mock(return_value=None))
    monkeypatch.setattr(module, "play_notification_sound", Mock())
    api.WEECHAT_HOOK_PROCESS_RUNNING = -1
    api.WEECHAT_HOOK_PROCESS_ERROR = -2
    monkeypatch.setattr(module, "find_program", Mock(return_value=None))
    original_send = module.send_notification
    monkeypatch.setattr(module, "send_notification", Mock())
    module.init_plugin()
    api.prnt.reset_mock()
    return SimpleNamespace(
        module=module, api=api, settings=settings, nicks=nicks,
        original_send=original_send,
    )


def emit(plugin, command, arguments="", *, sender="Friend", server="alpha",
         tags="", parameters=None, channel=""):
    """Dispatch through registered hooks using explicit native parser results.

    The mock deliberately does not implement an IRC parser. These fixtures use
    the documented irc_message_parse fields, including pre-3.4 responses that
    lack paramN. Assert that the original wire message reaches the native API.
    """
    raw = f"{tags}:{sender}!user@host {command}"
    if arguments:
        raw += f" {arguments}"
    parsed = {
        "nick": sender, "command": command, "arguments": arguments,
        "channel": channel,
    }
    if parameters is not None:
        parsed.update({
            f"param{index}": value
            for index, value in enumerate(parameters, start=1)
        })
        parsed["num_params"] = str(len(parameters))
    plugin.api.info_get_hashtable.return_value = parsed
    plugin.api.info_get_hashtable.reset_mock()
    signal = f"{server},irc_in_{command}"
    for call in plugin.api.hook_signal.call_args_list:
        pattern, callback, data = call.args
        if fnmatch.fnmatchcase(signal, pattern):
            result = getattr(plugin.module, callback)(data, signal, raw)
            assert result == plugin.api.WEECHAT_RC_OK
    return raw


@pytest.mark.parametrize("tags", ["", "@time=2026-01-01T00:00:00Z "])
@pytest.mark.parametrize("modern", [False, True])
@pytest.mark.parametrize("target,title", [
    ("#room", "🔔 Mention in #room"),
    ("&room", "🔔 Mention in &room"),
    ("MyNick", "💬 Private message"),
])
@pytest.mark.parametrize("message", ["MyNick", "hello there MyNick", ":MyNick"])
def test_privmsg_classification_and_complete_body(
        plugin, tags, modern, target, title, message):
    raw = emit(
        plugin, "PRIVMSG", f"{target} :{message}", tags=tags,
        parameters=[target, message] if modern else None,
    )
    urgency = "normal"
    plugin.module.send_notification.assert_called_once_with(
        title, f"Friend: {message}", urgency,
        event_type="mention" if target.startswith(("#", "&")) else "pv",
        sender="Friend",
    )
    plugin.api.info_get_hashtable.assert_called_once_with(
        "irc_message_parse", {"message": raw, "server": "alpha"},
    )


@pytest.mark.parametrize("target", ["#room", "MyNick"])
def test_single_word_without_trailing_colon(plugin, target):
    emit(plugin, "PRIVMSG", f"{target} MyNick")
    assert plugin.module.send_notification.call_count == 1
    assert plugin.module.send_notification.call_args.args[1] == "Friend: MyNick"


def test_server_specific_nicks_and_channel_types(plugin):
    emit(plugin, "PRIVMSG", "+room :OtherNick", server="beta")
    plugin.module.send_notification.assert_called_once_with(
        "🔔 Mention in +room", "Friend: OtherNick", "normal",
        event_type="mention", sender="Friend",
    )
    plugin.module.send_notification.reset_mock()
    emit(plugin, "PRIVMSG", "OtherNick :hello", server="beta")
    plugin.module.send_notification.assert_called_once_with(
        "💬 Private message", "Friend: hello", "normal",
        event_type="pv", sender="Friend",
    )
    plugin.module.send_notification.reset_mock()
    emit(plugin, "PRIVMSG", "#room :OtherNick", server="alpha")
    emit(plugin, "PRIVMSG", "OtherNick :hello", server="alpha")
    emit(plugin, "PRIVMSG", "MyNick :hello", server="missing")
    plugin.module.send_notification.assert_not_called()


@pytest.mark.parametrize("arguments,setting", [
    ("#room :MyNick", "notify.mention"),
    ("MyNick :hello", "notify.pv"),
])
def test_disabled_notifications_do_not_fall_through(plugin, arguments, setting):
    plugin.settings[setting] = "off"
    emit(plugin, "PRIVMSG", arguments, tags="@label=test ")
    plugin.module.send_notification.assert_not_called()


def test_message_filters_and_self_echoes(plugin):
    plugin.module.monitored_channels = {"#allowed"}
    emit(plugin, "PRIVMSG", "#other :MyNick")
    plugin.module.ignore_nicks = {"friend"}
    emit(plugin, "PRIVMSG", "#allowed :MyNick")
    emit(plugin, "PRIVMSG", "MyNick :hello")
    plugin.module.ignore_nicks.clear()
    emit(plugin, "PRIVMSG", "#allowed :MyNick", sender="MyNick")
    emit(plugin, "PRIVMSG", "Friend :hello", sender="MyNick")
    plugin.module.send_notification.assert_not_called()
    emit(plugin, "PRIVMSG", "MyNick :hello")
    plugin.module.send_notification.assert_called_once()


@pytest.mark.parametrize("command,arguments,channel,title,body,urgency", [
    ("NOTICE", "MyNick :hello", "", "📣 Notice", "Friend: hello", "low"),
    ("NOTICE", "#room hello", "#room", "📣 Notice", "Friend: hello", "low"),
])
@pytest.mark.parametrize("tags", ["", "@time=2026-01-01T00:00:00Z "])
def test_other_event_hooks_and_parsing(
        plugin, command, arguments, channel, title, body, urgency, tags):
    plugin.module.friends = {"friend"}
    plugin.settings["notify.quit"] = "on"
    raw = emit(plugin, command, arguments, channel=channel, tags=tags)
    plugin.module.send_notification.assert_called_once_with(
        title, body, urgency, event_type="notice", sender="Friend",
    )
    plugin.api.info_get_hashtable.assert_called_once_with(
        "irc_message_parse", {"message": raw, "server": "alpha"},
    )


@pytest.mark.parametrize("command,arguments", [
    ("NOTICE", "MyNick :hello"), ("JOIN", ":#room"), ("QUIT", ":bye"),
])
def test_other_event_settings(plugin, command, arguments):
    plugin.module.friends = {"friend"}
    plugin.settings[f"notify.{command.lower()}"] = "off"
    emit(plugin, command, arguments, channel="#room")
    plugin.module.send_notification.assert_not_called()


def test_service_notices_and_nonfriend_events_are_filtered(plugin):
    emit(plugin, "NOTICE", "MyNick :hello", sender="NickServ")
    emit(plugin, "JOIN", ":#room", channel="#room")
    plugin.settings["notify.quit"] = "on"
    emit(plugin, "QUIT", ":bye")
    plugin.module.send_notification.assert_not_called()


@pytest.mark.parametrize("parsed", [
    {}, {"command": "NOTICE", "nick": "Friend"},
    {"command": "PRIVMSG", "nick": ""},
    {"command": "PRIVMSG", "nick": "Friend", "arguments": "MyNick"},
])
def test_incomplete_or_wrong_event_is_ignored(plugin, parsed):
    plugin.api.info_get_hashtable.return_value = parsed
    assert plugin.module.on_privmsg("", "alpha,irc_in_privmsg", "invalid") == 0
    plugin.module.send_notification.assert_not_called()


def test_parser_failure_does_not_log_private_content(plugin):
    plugin.module.debug = True
    plugin.api.info_get_hashtable.side_effect = ValueError("private secret")
    assert plugin.module.on_privmsg("", "alpha,irc_in_privmsg", "secret") == 0
    plugin.module.send_notification.assert_not_called()
    assert "secret" not in str(plugin.api.prnt.call_args_list)


def test_repeated_real_messages_are_not_suppressed(plugin):
    for _ in range(2):
        emit(plugin, "PRIVMSG", "MyNick :hello")
    assert plugin.module.send_notification.call_count == 2


@pytest.mark.parametrize("debug", [False, True])
def test_notification_delivery_has_no_undefined_variables(plugin, debug):
    plugin.module.debug = debug
    plugin.settings["method.primary"] = "terminal"
    plugin.settings["method.fallback"] = "terminal"
    plugin.original_send("Test", "private body", "critical")
    output = [call.args[1] for call in plugin.api.prnt.call_args_list]
    assert output.count("Test: private body") == 1
    assert not any("private body" in line for line in output
                   if "[Surtr Alert debug]" in line)
    plugin.module.play_notification_sound.assert_called_once_with()


def test_delivery_fallback_runs_once(plugin):
    plugin.module.find_program.return_value = None
    plugin.original_send("Test", "body")
    plugin.api.prnt.assert_called_once_with("", "Test: body")
    plugin.module.play_notification_sound.assert_called_once_with()


def test_literal_nick_and_short_nick_mentions(plugin):
    plugin.nicks["alpha"] = "My[Nick"
    assert plugin.module.is_mention("My[Nick: hello", "alpha")
    assert not plugin.module.is_mention("MyNick: hello", "alpha")
    plugin.nicks["alpha"] = "AB"
    assert not plugin.module.is_mention("AB", "alpha")
    assert plugin.module.is_mention("@AB", "alpha")


def test_registration_preserves_existing_options(plugin):
    plugin.settings["notify.pv"] = "off"
    plugin.settings["friends.list"] = "Friend"
    plugin.api.hook_signal.reset_mock()
    plugin.module.init_plugin()
    assert plugin.settings["notify.pv"] == "off"
    assert plugin.settings["friends.list"] == "Friend"
    assert "friends.list.alpha" not in plugin.settings
    hooks = [call.args for call in plugin.api.hook_signal.call_args_list]
    assert ("*,irc_in_PRIVMSG", "on_privmsg", "") in hooks
    assert ("*,irc_in_NOTICE", "on_notice", "") in hooks
    assert ("*,irc_in_QUIT", "presence_signal_cb", "") in hooks
    assert not any("JOIN" in pattern for pattern, _, _ in hooks)
