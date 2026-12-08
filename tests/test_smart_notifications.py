"""Issue #7 regressions with streamed native WeeChat process callbacks."""

import pytest

from test_notification_delivery import delivery  # noqa: F401


ROOT = "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x123, 0x0\n"
TITLE = '_NET_WM_NAME(UTF8_STRING) = "weechat"\nWM_NAME(STRING) = "weechat"\n'


@pytest.fixture
def smart(delivery, monkeypatch):
    d = delivery
    d.available.add("xprop")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    d.settings["sound.cmd"] = "paplay test.oga"
    d.now = 100.0
    monkeypatch.setattr(d.module.time, "monotonic", lambda: d.now)
    return d


def emit(d, server="alpha", sender="Friend", kind="pv"):
    d.module.notify_event(server, sender, kind, "Title", "Private body")


def focused(d, start=0):
    d.result(start, out=ROOT)
    d.result(start + 1, out=TITLE)
    d.result(start + 2, out=ROOT)


def desktop_jobs(d):
    return [i for i, job in enumerate(d.jobs)
            if job[0] == "/usr/bin/notify-send"]


def test_focused_suppresses_delivery_and_sound_without_cooldown(smart):
    d = smart
    emit(d)
    focused(d)
    assert not desktop_jobs(d)
    assert len(d.jobs) == 3
    assert not d.module.cooldown_cache
    assert d.module.focus_pending is None
    d.api.prnt.assert_not_called()
    assert d.jobs[1][1] == {
        "arg1": "-id", "arg2": "0x123", "arg3": "_NET_WM_NAME",
        "arg4": "WM_NAME",
    }


@pytest.mark.parametrize("title", [
    '_NET_WM_NAME(UTF8_STRING) = "shell"\nWM_CLASS(STRING) = "kitty", "kitty"\n',
    '_NET_WM_NAME(UTF8_STRING) = "editor"\n',
    '_NET_WM_NAME(UTF8_STRING) = "weechat - other"\n',
])
def test_background_or_other_terminal_delivers(smart, title):
    d = smart
    emit(d)
    d.result(0, out=ROOT)
    d.result(1, out=title)
    assert desktop_jobs(d) == [2]
    d.result(2)
    assert d.jobs[3][0] == "/usr/bin/paplay"


@pytest.mark.parametrize("change", ["missing", "display", "wayland", "session"])
def test_unavailable_focus_fails_open(smart, monkeypatch, change):
    d = smart
    if change == "missing":
        d.available.remove("xprop")
    elif change == "display":
        monkeypatch.delenv("DISPLAY")
    elif change == "wayland":
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    else:
        monkeypatch.setenv("XDG_SESSION_TYPE", "tty")
    emit(d)
    assert desktop_jobs(d) == [0]


@pytest.mark.parametrize("stage", [0, 1, 2])
@pytest.mark.parametrize("code", [-2, 1, 137])
def test_errors_and_timeouts_release_once(smart, stage, code):
    d = smart
    emit(d)
    if stage >= 1:
        d.result(0, out=ROOT)
    if stage >= 2:
        d.result(1, out=TITLE)
    d.result(stage, code, err="untrusted process error")
    d.result(stage, code)
    assert desktop_jobs(d) == [stage + 1]
    assert d.module.focus_pending is None


@pytest.mark.parametrize("output", [
    "", "garbage", "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x0\n",
])
def test_unknown_active_window(smart, output):
    emit(smart)
    smart.result(0, out=output)
    assert desktop_jobs(smart) == [1]


def test_empty_hook_releases_without_stuck_batch(smart):
    smart.api.hook_process_hashtable.side_effect = lambda *args: ""
    emit(smart)
    assert smart.module.focus_pending is None
    assert not smart.module.pending_processes
    smart.api.prnt.assert_called_once_with("", "🔔 Title: Private body")


def test_streamed_callbacks_and_concurrent_events_share_probe(smart):
    d = smart
    for sender in ("One", "Two", "Three"):
        emit(d, sender=sender)
    assert len(d.jobs) == 1
    d.result(0, -1, ROOT[:20])
    assert len(d.jobs) == 1
    d.result(0, 0, ROOT[20:])
    d.result(1, -1, TITLE[:25])
    d.result(1, 0, TITLE[25:])
    d.result(2, out=ROOT)
    d.result(2, out=ROOT)
    assert len(d.jobs) == 3
    assert not d.module.pending_processes


def test_focus_changes_are_not_cached(smart):
    d = smart
    emit(d)
    focused(d)
    emit(d)
    d.result(3, out=ROOT)
    d.result(4, out=TITLE)
    d.result(5, out=ROOT.replace("0x123", "0x456"))
    assert desktop_jobs(d) == [6]
    # Returning to WeeChat must use a new snapshot.
    emit(d, sender="Other")
    focused(d, 7)
    assert desktop_jobs(d) == [6]


def test_cooldown_reserved_before_delivery_callback(smart):
    d = smart
    emit(d)
    emit(d, sender="FRIEND")
    d.result(0, out=ROOT)
    d.result(1, out='_NET_WM_NAME(UTF8_STRING) = "shell"\n')
    assert desktop_jobs(d) == [2]
    d.settings["focus.suppress"] = "off"
    d.now += 4.9
    emit(d)
    assert len(d.jobs) == 3  # No duplicate desktop process or sound.
    d.now = 105.0
    emit(d)
    assert desktop_jobs(d) == [2, 3]
    d.result(2)
    d.result(2)
    assert len(d.jobs) == 5
    assert d.jobs[4][0] == "/usr/bin/paplay"


def test_cooldown_isolated_by_server_sender_and_event(smart):
    d = smart
    d.settings["focus.suppress"] = "off"
    emit(d)
    emit(d, server="beta")
    emit(d, sender="Other")
    for kind in ("mention", "notice", "join", "quit"):
        emit(d, kind=kind)
    emit(d)
    assert len(desktop_jobs(d)) == 7


def test_cache_expiration_and_size_bound(smart, monkeypatch):
    d = smart
    d.settings["focus.suppress"] = "off"
    monkeypatch.setattr(d.module, "SMART_CACHE_LIMIT", 3)
    for index in range(8):
        emit(d, sender=str(index))
    assert len(d.module.cooldown_cache) == 3
    assert ("alpha", "0", "pv") not in d.module.cooldown_cache
    d.now += 5
    emit(d, sender="New")
    assert list(d.module.cooldown_cache) == [("alpha", "new", "pv")]


def test_pending_queue_bound_fails_open(smart, monkeypatch):
    monkeypatch.setattr(smart.module, "SMART_CACHE_LIMIT", 2)
    for sender in ("One", "Two", "Three"):
        emit(smart, sender=sender)
    assert len(smart.module.focus_pending["events"]) == 2
    assert desktop_jobs(smart) == [1]
    smart.result(0, -2)
    assert len(desktop_jobs(smart)) == 3


def test_disabled_settings_and_test_command(smart):
    d = smart
    d.settings.update({"focus.suppress": "off", "antispam.enabled": "off"})
    emit(d)
    emit(d)
    assert desktop_jobs(d) == [0, 1]
    assert not d.module.cooldown_cache
    d.settings.update({"focus.suppress": "on", "antispam.enabled": "on"})
    emit(d)
    # The explicit command bypasses even a pending focus decision.
    for _ in range(2):
        assert d.module.cmd_alert("", "", "test") == 0
    assert desktop_jobs(d) == [0, 1, 3, 4]
    assert not d.module.cooldown_cache
    d.result(3)
    assert d.jobs[5][0] == "/usr/bin/paplay"


@pytest.mark.parametrize("value", ["", "0", "-1", "1.5", "NaN", "86401", "x"])
def test_invalid_cooldown_defaults(smart, value):
    smart.settings["antispam.cooldown"] = value
    assert smart.module.cooldown_seconds() == 5


@pytest.mark.parametrize("value", ["1", "30", "86400"])
def test_valid_cooldown(smart, value):
    smart.settings["antispam.cooldown"] = value
    assert smart.module.cooldown_seconds() == int(value)


@pytest.mark.parametrize("value", ["", "  ", "bad\ntitle", "x" * 1025])
def test_invalid_title_defaults(smart, value):
    smart.settings["focus.window_title"] = value
    assert smart.module.focus_title() == "weechat"


def test_invalid_booleans_default_to_enabled(smart):
    for key in ("focus.suppress", "antispam.enabled"):
        smart.settings[key] = "invalid"
        assert smart.module.smart_enabled(key)


def test_custom_legacy_title_is_terminal_independent(smart):
    smart.settings["focus.window_title"] = "IRC console"
    emit(smart)
    smart.result(0, out=ROOT)
    smart.result(1, out='WM_NAME(STRING) = "IRC console"\n')
    smart.result(2, out=ROOT)
    assert not desktop_jobs(smart)


def test_ewmh_title_takes_precedence(smart):
    emit(smart)
    smart.result(0, out=ROOT)
    smart.result(1, out=(
        '_NET_WM_NAME(UTF8_STRING) = "shell"\n'
        'WM_NAME(STRING) = "weechat"\n'
    ))
    assert desktop_jobs(smart) == [2]


def test_missing_xprop_lookup_is_cached(smart):
    smart.available.remove("xprop")
    emit(smart)
    emit(smart, sender="Other")
    assert sum(call.args == ("xprop",)
               for call in smart.which.call_args_list) == 1
    assert desktop_jobs(smart) == [0, 1]


@pytest.mark.parametrize("key,value", [
    ("focus.suppress", "off"), ("focus.window_title", "Another title"),
])
def test_config_change_during_query_fails_open(smart, key, value):
    emit(smart)
    smart.settings[key] = value
    focused(smart)
    assert desktop_jobs(smart) == [3]


@pytest.mark.parametrize("command,kind,target", [
    ("PRIVMSG", "pv", "Me"), ("PRIVMSG", "mention", "#room"),
    ("NOTICE", "notice", "Me"), ("JOIN", "join", "#room"),
    ("QUIT", "quit", ""),
])
def test_irc_routes_event_identity_to_cooldown(smart, command, kind, target):
    d = smart
    d.settings.update({"focus.suppress": "off", "notify.quit": "on"})
    d.module.friends = {"friend"}
    d.api.info_get.side_effect = lambda name, args: (
        "Me" if name == "irc_nick" else ("1" if target == "#room" else "0")
    )
    d.api.info_get_hashtable.return_value = {
        "command": command, "nick": "Friend", "param1": target,
        "param2": "Me: hello", "channel": "#room",
    }
    callback = getattr(d.module, f"on_{command.lower()}")
    for _ in range(2):
        assert callback("", f"alpha,irc_in_{command.lower()}", "raw") == 0
    assert desktop_jobs(d) == [0]
    assert list(d.module.cooldown_cache) == [("alpha", "friend", kind)]
