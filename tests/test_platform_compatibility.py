"""Issue #15: capability evidence and asynchronous diagnostic regressions."""

import pytest

from test_notification_delivery import delivery  # noqa: F401


@pytest.fixture
def platform_env(delivery, monkeypatch):
    d = delivery
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE", "WT_SESSION",
                "WSL_INTEROP", "PULSE_SERVER", "XDG_RUNTIME_DIR"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(d.module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(d.module.platform, "release", lambda: "6.8.0-generic")
    monkeypatch.setattr(d.module.os.path, "isdir", lambda path: False)
    monkeypatch.setattr(d.module.os.path, "exists", lambda path: False)
    monkeypatch.setattr(d.module, "read_system_file", lambda path:
                        'PRETTY_NAME="Ubuntu 24.04 LTS"\n')
    d.api.info_get.return_value = "4.1.1"
    return d


def printed(d):
    return "\n".join(call.args[1] for call in d.api.prnt.call_args_list)


def test_native_linux_and_distribution(platform_env):
    info = platform_env.module.environment_info()
    assert info["platform"] == "Native Linux"
    assert info["distribution"] == "Ubuntu 24.04 LTS"
    assert info["display"] == "Headless (no display hints)"


@pytest.mark.parametrize("kernel", ["5.15.0-microsoft-standard-WSL2", "4.4.0-Microsoft"])
def test_wsl_and_wslg(platform_env, monkeypatch, kernel):
    d = platform_env
    monkeypatch.setattr(d.module.platform, "release", lambda: kernel)
    assert d.module.environment_info()["platform"] == "WSL"
    monkeypatch.setattr(d.module.os.path, "isdir", lambda path: path == "/mnt/wslg")
    monkeypatch.setattr(d.module.os.path, "exists", lambda path: path == "/mnt/wslg/PulseServer")
    info = d.module.environment_info()
    assert info["platform"] == "WSL + WSLg hints"
    assert "PulseAudio endpoint hint" in info["audio"]


@pytest.mark.parametrize("variables,expected", [
    ({"DISPLAY": ":0"}, "X11 hints"),
    ({"WAYLAND_DISPLAY": "wayland-0"}, "Wayland hints"),
    ({"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"}, "Wayland + X11 hints"),
    ({}, "Headless (no display hints)"),
])
def test_display_hints_are_not_backend_proof(platform_env, monkeypatch, variables, expected):
    for key, value in variables.items():
        monkeypatch.setenv(key, value)
    assert platform_env.module.environment_info()["display"] == expected
    platform_env.module.display_doctor()
    assert "Unverified — " + expected in printed(platform_env)


@pytest.mark.parametrize("variables", [{}, {"WAYLAND_DISPLAY": "wayland-0"},
                                       {"DISPLAY": ":0", "WT_SESSION": "opaque"}])
def test_unsupported_focus_never_queries_x11(platform_env, monkeypatch, variables):
    d = platform_env
    d.available.add("xprop")
    d.settings.update({"method.primary": "terminal", "sound.enabled": "off"})
    for key, value in variables.items():
        monkeypatch.setenv(key, value)
    assert d.module.focus_capability()[0] == "Unsupported"
    d.module.notify_event("server", "friend", "pv", "Title", "Body")
    assert not d.jobs
    assert "Title: Body" in printed(d)


def test_failed_x11_query_backs_off(platform_env, monkeypatch):
    d = platform_env
    monkeypatch.setenv("DISPLAY", ":0")
    d.available.add("xprop")
    d.settings.update({"method.primary": "terminal", "sound.enabled": "off",
                       "antispam.enabled": "off"})
    d.module.notify_event("server", "friend", "pv", "Title", "Body")
    d.result(0, -2)
    d.module.notify_event("server", "friend", "pv", "Title", "Body")
    assert len(d.jobs) == 1
    assert printed(d).count("Title: Body") == 2


@pytest.mark.parametrize("code,output,state", [
    (0, "(true,)\n", "Available"), (0, "(false,)\n", "Missing"),
    (-2, "", "Unverified"), (1, "", "Unverified"),
    (0, "unexpected private output", "Unverified"),
])
def test_notification_service_diagnostic(platform_env, code, output, state):
    d = platform_env
    d.available.add("gdbus")
    before = dict(d.settings)
    d.module.cmd_alert("", "", "doctor")
    assert len(d.jobs) == 1
    assert d.jobs[0][2] == d.module.PROCESS_TIMEOUT
    d.result(0, -1, "")
    d.result(0, code, output, "secret stderr")
    count = d.api.prnt.call_count
    d.result(0, code, output)
    assert d.api.prnt.call_count == count
    assert "🔔 Service:" in printed(d)
    assert state + " — " in printed(d).split("🔔 Service:")[-1]
    assert "secret" not in printed(d)
    assert "unexpected private output" not in printed(d)
    assert before == d.settings
    assert not d.module.pending_processes


def test_missing_optional_tools_and_files_do_not_prevent_diagnostics(platform_env, monkeypatch):
    d = platform_env
    d.available.clear()
    monkeypatch.setattr(d.module.os.path, "isfile", lambda path: False)
    d.module.display_doctor()
    assert not d.jobs
    report = printed(d)
    assert "Optional gdbus missing" in report
    assert "Missing" in report
    assert "4.1.1" in report
    assert d.module.get_sound_command() == []


@pytest.mark.parametrize("code,state", [(0, "Available"), (-2, "Unverified"), (1, "Unverified")])
def test_audio_service_diagnostics(platform_env, code, state):
    d = platform_env
    d.available.add("pactl")
    d.module.display_doctor()
    assert d.jobs[0][0] == "/usr/bin/pactl"
    assert d.jobs[0][2] == 2000
    d.result(0, code, "server address with credentials", "private error")
    assert state in printed(d).split("🔊 Pulse service:")[-1]
    assert "credentials" not in printed(d)


def test_pipewire_and_alsa_are_hints(platform_env, monkeypatch):
    d = platform_env
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/example")
    monkeypatch.setattr(d.module.os.path, "exists", lambda path:
                        path.endswith(("pipewire-0", "pulse/native")))
    monkeypatch.setattr(d.module.os.path, "isdir", lambda path: path == "/dev/snd")
    audio = d.module.environment_info()["audio"]
    assert "PipeWire" in audio and "PulseAudio" in audio and "ALSA" in audio
    assert "unverified" in audio


def test_automatic_player_falls_back_to_alsa_wav(platform_env):
    d = platform_env
    d.available.clear()
    d.available.add("aplay")
    command = d.module.get_sound_command()
    assert command[0] == "aplay"
    assert command[-1].endswith("message.wav")


def test_no_default_files_means_no_placeholder_audio(platform_env, monkeypatch):
    d = platform_env
    monkeypatch.setattr(d.module.os.path, "isfile", lambda path: False)
    d.module.play_notification_sound()
    assert not d.jobs


def test_missing_service_delivery_uses_fallback_once(platform_env):
    d = platform_env
    d.settings["sound.cmd"] = "paplay custom.oga"
    d.module.send_notification("Title", "Body")
    d.result(0, 1, err="org.freedesktop.Notifications unavailable")
    d.result(0, 1)
    assert printed(d).count("Title: Body") == 1
    assert len(d.jobs) == 2
    d.result(1, -2)
    assert len(d.jobs) == 2


def test_process_api_absent_fails_open(platform_env, monkeypatch):
    d = platform_env
    monkeypatch.delattr(d.api, "hook_process_hashtable")
    d.settings["sound.enabled"] = "off"
    d.module.send_notification("Title", "Body")
    assert "Title: Body" in printed(d)
    assert not d.module.pending_processes


def test_doctor_refreshes_missing_executable_cache(platform_env):
    d = platform_env
    assert d.module.find_program("gdbus") is None
    d.available.add("gdbus")
    d.module.display_doctor()
    assert d.jobs[0][0] == "/usr/bin/gdbus"


def test_hook_failure_completes_diagnostics_without_configuration_writes(platform_env):
    d = platform_env
    d.available.update({"gdbus", "pactl"})
    d.api.hook_process_hashtable.side_effect = RuntimeError("private failure")
    d.module.display_doctor()
    assert not d.module.pending_processes
    assert "query failed/timed out" in printed(d)
    assert "private failure" not in printed(d)
    d.api.config_set_plugin.assert_not_called()
    d.api.config_unset_plugin.assert_not_called()


def test_custom_missing_player_is_not_available_in_doctor(platform_env):
    d = platform_env
    d.settings["sound.cmd"] = "missing-player custom.oga"
    before = dict(d.settings)
    d.module.display_doctor()
    assert "Missing" in printed(d).split("Sound selection:")[1].splitlines()[0]
    assert d.settings == before
