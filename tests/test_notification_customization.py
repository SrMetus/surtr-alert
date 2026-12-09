"""Issue #11 coverage using native asynchronous WeeChat API mocks."""

import pytest

from test_irc_events import emit, plugin  # noqa: F401
from test_notification_delivery import arguments, delivery  # noqa: F401
from test_smart_notifications import (  # noqa: F401
    ROOT, desktop_jobs, smart,
)
from test_friend_presence import presence, tracker  # noqa: F401


@pytest.fixture
def custom(delivery, monkeypatch):
    d = delivery
    d.settings["focus.suppress"] = "off"
    d.api.config_set_plugin.side_effect = d.settings.__setitem__
    d.wall = 1700000000
    monkeypatch.setattr(d.module.time, "time", lambda: d.wall)
    return d


@pytest.mark.parametrize("kind", ["pv", "mention", "notice", "join", "quit"])
def test_event_sound_overrides_global_command_and_file(custom, tmp_path, kind):
    d = custom
    sound = tmp_path / "event $(literal) sound.oga"
    sound.write_bytes(b"placeholder")
    d.settings.update({f"sound.{kind}": str(sound),
                       "sound.cmd": "paplay global.oga"})
    d.module.notify_event("alpha", "Friend", kind, "Title", "Body")
    assert len(d.jobs) == 1
    d.result(0)
    assert d.jobs[1][0] == "/usr/bin/ffplay"
    assert arguments(d.jobs[1])[-1] == str(sound)
    d.result(0)
    assert len(d.jobs) == 2


@pytest.mark.parametrize("path", ["", "/missing/sound", "/tmp", "bad\x00path"])
def test_invalid_event_sound_uses_global_configuration(custom, path):
    custom.settings.update({"sound.pv": path, "sound.cmd": "paplay global.oga"})
    custom.module.play_notification_sound("pv")
    assert arguments(custom.jobs[0]) == ["global.oga"]


def test_invalid_event_sound_falls_back_to_global_file(custom, tmp_path):
    sound = tmp_path / "global.oga"
    sound.write_bytes(b"placeholder")
    custom.settings.update({"sound.pv": "/missing", "sound.file": str(sound)})
    custom.module.play_notification_sound("pv")
    assert arguments(custom.jobs[0])[-1] == str(sound)
    custom.settings["sound.enabled"] = "off"
    custom.module.play_notification_sound("pv")
    assert len(custom.jobs) == 1


@pytest.mark.parametrize("action", ["0", "-1", "1.5", "10081", "9" * 100,
                                    "nan", "on extra", "", "+30"])
def test_invalid_dnd_commands_do_not_change_configuration(custom, action):
    before = dict(custom.settings)
    custom.module.cmd_alert("", "", f"dnd {action}")
    assert custom.settings == before
    assert "Usage:" in str(custom.api.prnt.call_args)


def test_timed_dnd_expires_and_persists_configuration(custom):
    d = custom
    d.module.cmd_alert("", "", "dnd 30")
    assert d.settings["dnd.until"] == str(d.wall + 1800)
    assert d.settings["dnd.enabled"] == "on"
    d.wall += 1799
    assert d.module.dnd_active()
    d.module.cmd_alert("", "", "dnd status")
    d.wall += 1
    assert d.module.customization_timer_cb("", 0) == 0
    assert not d.module.dnd_active()
    assert d.settings["dnd.enabled"] == "off"
    d.module.send_notification("Title", "Body")
    assert len(d.jobs) == 1


def test_reload_preserves_modes_and_deadline(plugin, monkeypatch):
    plugin.settings.update({"dnd.enabled": "on", "dnd.until": "2000000000",
                            "privacy.enabled": "on"})
    monkeypatch.setattr(plugin.module.time, "time", lambda: 1900000000)
    plugin.module.init_plugin()
    assert plugin.module.dnd_active()
    assert plugin.module.privacy_enabled()
    assert plugin.settings["dnd.until"] == "2000000000"


@pytest.mark.parametrize("deadline", ["invalid", "-1", "nan", "1.5", "9" * 100])
def test_invalid_dnd_configuration_fails_closed(custom, deadline):
    custom.settings.update({"dnd.enabled": "invalid", "dnd.until": deadline})
    assert custom.module.dnd_active()
    custom.module.send_notification("Title", "Secret")
    assert not custom.jobs


@pytest.mark.parametrize("method", ["notify-send", "zenity", "terminal", "log"])
def test_dnd_blocks_all_methods_sound_and_explicit_test(custom, method):
    d = custom
    d.settings["method.primary"] = method
    d.module.cmd_alert("", "", "dnd on")
    d.api.prnt.reset_mock()
    d.module.cmd_alert("", "", "test")
    d.module.notify_event("alpha", "Friend", "pv", "Title", "Secret")
    d.module.play_notification_sound("pv")
    assert not d.jobs
    assert not d.module.cooldown_cache
    d.api.prnt.assert_not_called()


@pytest.mark.parametrize("code", [0, 1, -2])
def test_dnd_cancels_delivery_callbacks_even_after_disabled(custom, code):
    d = custom
    d.module.send_notification("Title", "Secret")
    d.module.cmd_alert("", "", "dnd on")
    d.api.unhook.assert_called_once_with("0x1")
    d.module.cmd_alert("", "", "dnd off")
    d.api.prnt.reset_mock()
    d.result(0, code, "Secret", "Secret")
    assert len(d.jobs) == 1
    assert not d.module.pending_processes
    d.api.prnt.assert_not_called()


@pytest.mark.parametrize("mode", ["dnd", "privacy"])
def test_mode_toggle_discards_focus_queue_and_stale_callbacks(smart, mode):
    d = smart
    d.api.config_set_plugin.side_effect = d.settings.__setitem__
    d.module.notify_event("alpha", "Friend", "mention", "Mention", "Secret")
    d.module.cmd_alert("", "", f"{mode} on")
    d.module.cmd_alert("", "", f"{mode} off")
    d.result(0, out=ROOT)
    assert d.module.focus_pending is None
    assert not d.module.pending_processes
    assert not desktop_jobs(d)


def test_direct_config_change_cancels_pending_log(custom):
    d = custom
    d.settings["method.primary"] = "log"
    d.module.send_notification("Title", "Secret")
    d.settings["dnd.enabled"] = "on"
    d.module.customization_config_cb(
        "", "plugins.var.python.surtr_alert.dnd.enabled", "on",
    )
    assert d.module.write_notification_log(d.jobs[0][4]) == "error"
    d.settings["dnd.enabled"] = "off"
    d.result(0, 1)
    assert len(d.jobs) == 1


def test_dnd_preserves_friend_presence_and_revisions(presence):
    p = presence
    state = tracker(p)
    initial_revision = state.serial
    state.observe("Friend", "offline")
    p.module.cmd_alert("", "", "dnd on")
    state.observe("Friend", "online")
    state.observe("Friend", "offline")
    assert state.states["friend"] == "offline"
    assert state.revisions["friend"] == initial_revision + 3
    p.module.send_notification.assert_not_called()
    p.module.cmd_alert("", "", "dnd off")
    state.observe("Friend", "online")
    p.module.send_notification.assert_called_once()


@pytest.mark.parametrize("kind", ["pv", "mention", "notice"])
@pytest.mark.parametrize("method", ["notify-send", "zenity", "terminal", "log"])
def test_privacy_protects_all_delivery_methods(custom, tmp_path, monkeypatch,
                                              kind, method):
    d = custom
    monkeypatch.setattr(d.module.Path, "home", lambda: tmp_path)
    d.settings.update({"privacy.enabled": "on", "method.primary": method,
                       "sound.enabled": "off"})
    d.module.debug = True
    d.module.notify_event("alpha", "Friend", kind, f"{kind} in #room", "Secret")
    assert "Secret" not in str(d.jobs)
    assert "Secret" not in str(d.api.prnt.call_args_list)
    if method == "log":
        assert d.module.write_notification_log(d.jobs[0][4]) == "ok"
        text = (tmp_path / ".weechat/logs/surtr_alert.log").read_text()
        assert "Secret" not in text
        assert "Friend" in text and "#room" in text and kind in text
    elif method != "terminal":
        assert "Friend: [content hidden]" in " ".join(arguments(d.jobs[0]))
        d.result(0, -2, "Secret", "Secret")
        assert "Secret" not in str(d.api.prnt.call_args_list)
        assert "Friend: [content hidden]" in str(d.api.prnt.call_args_list)


def test_privacy_notice_preserves_channel_and_sender(plugin):
    plugin.settings["privacy.enabled"] = "on"
    emit(plugin, "NOTICE", "#room :Secret")
    call = plugin.module.send_notification.call_args
    assert "#room" in call.args[0]
    assert call.args[1] == "Friend: [content hidden]"


def test_privacy_invalid_setting_and_command(custom):
    d = custom
    d.settings["privacy.enabled"] = "invalid"
    assert d.module.privacy_enabled()
    d.module.cmd_alert("", "", "privacy 30")
    assert d.settings["privacy.enabled"] == "invalid"
    d.module.cmd_alert("", "", "privacy off")
    assert not d.module.privacy_enabled()
    d.module.cmd_alert("", "", "privacy on")
    d.module.cmd_alert("", "", "privacy status")
    assert d.module.privacy_enabled()


def test_privacy_enable_cancels_inflight_delivery(custom):
    d = custom
    d.module.notify_event("alpha", "Friend", "pv", "Title", "Secret")
    d.module.cmd_alert("", "", "privacy on")
    d.api.prnt.reset_mock()
    d.result(0, -2, "Secret", "Secret")
    assert len(d.jobs) == 1
    d.api.prnt.assert_not_called()


def test_dnd_cancels_active_sound(custom):
    d = custom
    d.module.send_notification("Title", "Body")
    d.result(0)
    assert len(d.jobs) == 2
    d.module.cmd_alert("", "", "dnd on")
    d.api.unhook.assert_called_once_with("0x2")
    d.module.cmd_alert("", "", "dnd off")
    d.result(1, -2)
    assert not d.module.pending_processes
    assert len(d.jobs) == 2


def test_private_focus_queue_remains_redacted_after_privacy_disabled(smart):
    d = smart
    d.settings["privacy.enabled"] = "on"
    d.module.notify_event("alpha", "Friend", "pv", "Private message", "Secret")
    assert "Secret" not in str(d.module.focus_pending)
    d.settings["privacy.enabled"] = "off"
    d.result(0, -2)
    assert arguments(d.jobs[1])[-1] == "Friend: [content hidden]"


def test_direct_privacy_setting_cancels_delivery(custom):
    d = custom
    d.module.send_notification("Title", "Secret")
    d.settings["privacy.enabled"] = "on"
    d.module.customization_config_cb(
        "", "plugins.var.python.surtr_alert.privacy.enabled", "on",
    )
    d.result(0, -2)
    assert not d.module.pending_processes
    assert len(d.jobs) == 1
    d.api.prnt.assert_not_called()


def test_unreadable_event_file_uses_global_command(custom, tmp_path, monkeypatch):
    sound = tmp_path / "unreadable.oga"
    sound.write_bytes(b"placeholder")
    custom.settings.update({"sound.pv": str(sound),
                            "sound.cmd": "paplay global.oga"})
    monkeypatch.setattr(custom.module.os, "access", lambda *args: False)
    custom.module.play_notification_sound("pv")
    assert arguments(custom.jobs[0]) == ["global.oga"]


def test_privacy_keeps_friend_status(custom):
    custom.settings.update({"privacy.enabled": "on", "sound.enabled": "off"})
    custom.module.notify_event(
        "alpha", "Friend", "join", "Friend online", "Friend is online on alpha",
    )
    assert arguments(custom.jobs[0])[-1] == "Friend is online on alpha"
