"""Issue #5 regressions using the WeeChat 4.10.5 process callback contract."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


@pytest.fixture
def delivery(monkeypatch, tmp_path):
    monkeypatch.delenv("WT_SESSION", raising=False)
    api = Mock()
    api.color.return_value = ""
    api.WEECHAT_RC_OK = 0
    api.WEECHAT_HOOK_PROCESS_RUNNING = -1
    api.WEECHAT_HOOK_PROCESS_ERROR = -2
    monkeypatch.setitem(sys.modules, "weechat", api)
    source = Path(__file__).resolve().parents[1] / "surtr_alert.py"
    spec = importlib.util.spec_from_file_location("delivery_test", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    settings = dict(module.OPTIONS)
    monkeypatch.setattr(module, "get_config", lambda key, default=None:
                        settings.get(key, default))
    available = {"notify-send", "zenity", "paplay", "ffplay"}
    which = Mock(side_effect=lambda name:
                 f"/usr/bin/{name}" if name in available else None)
    monkeypatch.setattr(module.shutil, "which", which)
    # Deterministic readable defaults, independent of the host's sound themes.
    sound_root = tmp_path / "share"
    stereo = sound_root / "sounds" / "freedesktop" / "stereo"
    stereo.mkdir(parents=True)
    (stereo / "message.oga").write_bytes(b"audio placeholder")
    (stereo / "message.wav").write_bytes(b"audio placeholder")
    original_expanduser = module.os.path.expanduser
    monkeypatch.setattr(module.os.path, "expanduser", lambda value:
                        str(sound_root) if value == "~/.local/share"
                        else original_expanduser(value))
    jobs = []

    def register(command, options, timeout, callback, data):
        # Hooks return a pointer string. Callbacks arrive later, possibly more
        # than once with RUNNING before the one terminal result.
        assert isinstance(command, str)
        assert all(isinstance(k, str) and isinstance(v, str)
                   for k, v in options.items())
        assert isinstance(timeout, int) and timeout > 0
        jobs.append((command, dict(options), timeout, callback, data))
        return f"0x{len(jobs):x}"

    api.hook_process_hashtable.side_effect = register
    api.hook_process.side_effect = (
        lambda command, timeout, callback, data:
        register(command, {}, timeout, callback, data)
    )

    def result(index, code=0, out="", err=""):
        command, _, _, callback, data = jobs[index]
        assert getattr(module, callback)(data, command, code, out, err) == 0

    return SimpleNamespace(module=module, api=api, settings=settings,
                           available=available, which=which, jobs=jobs,
                           result=result)


def arguments(job):
    return [job[1][f"arg{i}"] for i in range(1, len(job[1]) + 1)]


def test_async_delivery_safe_arguments_and_single_sound(delivery):
    d = delivery
    title = "--help; $(touch /tmp/unwanted)"
    body = "private `command` text\nwith 'quotes' & symbols"
    d.module.send_notification(title, body)
    assert len(d.jobs) == 1
    assert d.jobs[0][0] == "/usr/bin/notify-send"
    assert arguments(d.jobs[0]) == [
        "-u", "normal", "-t", "5000", "-a", "WeeChat", "--", title, body,
    ]
    assert d.jobs[0][2] == 2000
    d.result(0, -1, "partial output", "partial error")
    assert len(d.jobs) == 1
    d.result(0)
    assert len(d.jobs) == 2
    assert d.jobs[1][0] == "/usr/bin/paplay"
    d.result(0)  # A stale callback must not play another sound.
    d.result(1)
    d.result(1)
    assert len(d.jobs) == 2
    assert not d.module.pending_processes
    d.api.prnt.assert_not_called()


@pytest.mark.parametrize("code", [1, 127, -2, 137])
def test_failure_timeout_and_missing_process_use_fallback_once(delivery, code):
    d = delivery
    d.module.send_notification("Title", "Body")
    d.result(0, code, err="private process details")
    d.result(0, code)
    d.api.prnt.assert_called_once_with("", "Title: Body")
    assert len(d.jobs) == 2
    d.result(1, -2)
    assert not d.module.pending_processes
    assert len(d.jobs) == 2


@pytest.mark.parametrize("failure", ["missing", "empty_hook", "exception"])
def test_launch_failures(delivery, failure):
    d = delivery
    d.settings["sound.enabled"] = "off"
    if failure == "missing":
        d.available.remove("notify-send")
    elif failure == "empty_hook":
        d.api.hook_process_hashtable.side_effect = lambda *args: ""
    else:
        d.api.hook_process_hashtable.side_effect = RuntimeError("failed")
    d.module.send_notification("Title", "Body")
    d.api.prnt.assert_called_once_with("", "Title: Body")
    assert not d.module.pending_processes


def test_distinct_async_fallback_and_concurrent_notifications(delivery):
    d = delivery
    d.settings["method.fallback"] = "zenity"
    d.settings["sound.enabled"] = "off"
    d.module.send_notification("First", "body")
    d.module.send_notification("Second", "body")
    d.result(0, 2)
    assert len(d.jobs) == 3
    assert d.jobs[2][0] == "/usr/bin/zenity"
    d.result(0, 2)
    d.result(1)
    d.result(2)
    assert len(d.jobs) == 3
    assert not d.module.pending_processes


def test_identical_primary_and_fallback_are_not_retried(delivery):
    d = delivery
    d.settings["method.fallback"] = "notify-send"
    d.module.send_notification("Title", "Body")
    d.result(0, 1)
    assert [job[0] for job in d.jobs] == [
        "/usr/bin/notify-send", "/usr/bin/paplay",
    ]


@pytest.mark.parametrize("value,expected", [
    ("5000", 5000), ("1", 1), ("86400000", 86400000), (" 2500 ", 2500),
    ("0", 5000), ("-1", 5000), ("invalid", 5000), ("", 5000),
    ("1.5", 5000), ("86400001", 5000), ("9" * 100, 5000),
])
def test_timeout_validation(delivery, value, expected):
    delivery.settings["notification.timeout"] = value
    delivery.module.send_notification("Title", "Body")
    assert arguments(delivery.jobs[0])[3] == str(expected)
    assert delivery.settings["notification.timeout"] == value


@pytest.mark.parametrize("code", [0, 1, 5])
def test_zenity_expiration_and_dismissal_do_not_trigger_fallback(delivery, code):
    d = delivery
    d.settings.update({"method.primary": "zenity",
                       "notification.timeout": "1501", "sound.enabled": "off"})
    d.module.send_notification("--title", "$(untrusted)")
    assert arguments(d.jobs[0]) == [
        "--info", "--no-markup", "--title=--title",
        "--text=$(untrusted)", "--timeout=2",
    ]
    assert d.jobs[0][2] == 4000
    d.result(0, code)
    d.api.prnt.assert_not_called()
    assert not d.module.pending_processes


def test_zenity_process_timeout_is_a_failure(delivery):
    delivery.settings["method.primary"] = "zenity"
    delivery.settings["sound.enabled"] = "off"
    delivery.module.send_notification("Title", "Body")
    delivery.result(0, -2)
    delivery.api.prnt.assert_called_once_with("", "Title: Body")


def test_executable_detection_caches_successes_and_misses(delivery):
    d = delivery
    for _ in range(2):
        assert d.module.find_program("missing") is None
        assert d.module.detect_sound_system() == "paplay"
        assert d.module.find_program("notify-send") == "/usr/bin/notify-send"
    assert d.which.call_count == 3


def test_custom_sound_command_uses_separate_literal_arguments(delivery):
    d = delivery
    d.settings["sound.cmd"] = 'paplay "/tmp/custom sound.oga" "$(whoami)"'
    d.module.play_notification_sound()
    assert arguments(d.jobs[0]) == ["/tmp/custom sound.oga", "$(whoami)"]
    assert d.jobs[0][2] == 30000


@pytest.mark.parametrize("command", ['paplay "unclosed', 'sh -c "echo test"',
                                     '/bin/bash -c "echo test"', "   "])
def test_invalid_or_shell_sound_commands_do_not_launch(delivery, command):
    delivery.settings["sound.cmd"] = command
    delivery.module.play_notification_sound()
    assert not delivery.jobs


def test_custom_sound_file_with_spaces(delivery, tmp_path):
    sound = tmp_path / "my sound.oga"
    sound.write_bytes(b"test audio placeholder")
    delivery.settings["sound.file"] = str(sound)
    delivery.module.play_notification_sound()
    assert delivery.jobs[0][0] == "/usr/bin/ffplay"
    assert arguments(delivery.jobs[0])[-1] == str(sound)
    delivery.available.remove("ffplay")
    delivery.module.program_cache.clear()
    delivery.module.play_notification_sound()
    assert delivery.jobs[1][0] == "/usr/bin/paplay"
    assert arguments(delivery.jobs[1]) == [str(sound)]


@pytest.mark.parametrize("player", ["aplay", "canberra-gtk-play"])
def test_other_audio_players_remain_available(delivery, player):
    delivery.available.clear()
    delivery.available.add(player)
    delivery.module.play_notification_sound()
    assert delivery.jobs[0][0] == f"/usr/bin/{player}"
    assert not any(value in ("||", "2>/dev/null")
                   for value in arguments(delivery.jobs[0]))


def test_audio_failure_does_not_restart_notification(delivery):
    delivery.settings["method.primary"] = "terminal"
    delivery.module.send_notification("Title", "Body")
    delivery.result(0, -2)
    delivery.result(0, -2)
    assert len(delivery.jobs) == 1
    delivery.api.prnt.assert_called_once_with("", "Title: Body")


def test_missing_audio_program_is_cached_without_retry(delivery):
    delivery.settings["sound.cmd"] = "missing-player /tmp/sound.oga"
    delivery.module.play_notification_sound()
    delivery.module.play_notification_sound()
    assert not delivery.jobs
    assert not delivery.module.pending_processes
    delivery.which.assert_called_once_with("missing-player")


def test_argumentless_program_path_is_quoted_for_weechat(delivery):
    delivery.settings["sound.cmd"] = '"/tmp/audio player"'
    delivery.which.side_effect = None
    delivery.which.return_value = "/tmp/audio player"
    delivery.module.play_notification_sound()
    assert delivery.jobs[0][0] == "'/tmp/audio player'"
    assert delivery.jobs[0][1] == {}


@pytest.mark.parametrize("target,message", [
    ("MyNick", "hello"), ("#room", "@MyNick"),
])
def test_uppercase_irc_signals_use_normal_desktop_urgency(
        delivery, target, message):
    d = delivery
    d.api.info_get.side_effect = lambda name, args: (
        "MyNick" if name == "irc_nick" else "1" if target == "#room" else "0"
    )
    d.api.info_get_hashtable.return_value = {
        "command": "PRIVMSG", "nick": "Friend", "param1": target,
        "param2": message,
    }
    raw = f"@label=test :Friend!user@host PRIVMSG {target} :{message}"
    assert d.module.on_privmsg("", "alpha,irc_in_PRIVMSG", raw) == 0
    assert len(d.jobs) == 1
    assert arguments(d.jobs[0])[:4] == ["-u", "normal", "-t", "5000"]
    d.api.info_get_hashtable.assert_called_once_with(
        "irc_message_parse", {"message": raw, "server": "alpha"},
    )


def test_log_is_deferred_and_worker_status_is_accumulated(delivery, tmp_path,
                                                       monkeypatch):
    d = delivery
    monkeypatch.setattr(d.module.Path, "home", lambda: tmp_path)
    d.settings.update({"method.primary": "log", "sound.enabled": "off"})
    d.module.send_notification("Title", "Body")
    log = tmp_path / ".weechat" / "logs" / "surtr_alert.log"
    assert not log.exists()
    assert d.jobs[0][0] == "func:write_notification_log"
    # Emulate the child function's string result, then its streamed callbacks.
    status = d.module.write_notification_log(d.jobs[0][4])
    assert status == "ok"
    assert "[Title] Body\n" in log.read_text(encoding="utf-8")
    d.result(0, -1, "o")
    d.result(0, 0, "k")
    d.api.prnt.assert_not_called()
    assert not d.module.pending_processes


def test_log_write_failure_uses_fallback(delivery, tmp_path, monkeypatch):
    d = delivery
    (tmp_path / ".weechat").write_text("not a directory")
    monkeypatch.setattr(d.module.Path, "home", lambda: tmp_path)
    d.settings.update({"method.primary": "log", "sound.enabled": "off"})
    d.module.send_notification("Title", "Body")
    status = d.module.write_notification_log(d.jobs[0][4])
    assert status == "error"
    d.result(0, 0, status)
    d.api.prnt.assert_called_once_with("", "Title: Body")


def test_debug_does_not_expose_process_output(delivery):
    d = delivery
    d.module.debug = True
    d.settings.update({"method.fallback": "notify-send", "sound.enabled": "off"})
    d.module.send_notification("private title", "private body")
    d.result(0, 1, "private output", "private error")
    assert "private" not in str(d.api.prnt.call_args_list)
