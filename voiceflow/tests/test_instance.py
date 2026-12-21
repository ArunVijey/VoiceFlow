import os
import instance


def test_pid_roundtrip_and_conditional_remove(tmp_path):
    p = tmp_path / "v.pid"
    assert instance.read_pid(p) is None
    instance.write_pid(p, 1234)
    assert instance.read_pid(p) == 1234
    instance.remove_pid(p, only_if_pid=999)
    assert p.exists()
    instance.remove_pid(p, only_if_pid=1234)
    assert not p.exists()
    instance.remove_pid(p)  # missing file is fine


def test_write_pid_defaults_to_current(tmp_path):
    p = tmp_path / "v.pid"
    instance.write_pid(p)
    assert instance.read_pid(p) == os.getpid()


def test_single_instance_mutex():
    name = f"Local\\VoiceFlow_Test_{os.getpid()}"
    assert instance.acquire_single_instance(name) is True
    assert instance.acquire_single_instance(name) is False


def test_is_voiceflow_process(tmp_path):
    cmd = f'"C:\\x\\pythonw.exe" "{tmp_path}\\app.py"'
    assert instance.is_voiceflow_process(("C:\\x\\pythonw.exe", cmd), tmp_path)
    assert not instance.is_voiceflow_process(("C:\\x\\notepad.exe", cmd), tmp_path)
    assert not instance.is_voiceflow_process(("C:\\x\\pythonw.exe", "other.py"), tmp_path)
    assert not instance.is_voiceflow_process(None, tmp_path)


def test_stop_no_pid_file(tmp_path):
    msg = instance.stop_running(tmp_path / "v.pid", tmp_path, info_fn=lambda p: None)
    assert "not running" in msg


def test_stop_stale_pid_not_killed(tmp_path):
    p = tmp_path / "v.pid"
    instance.write_pid(p, 4242)
    killed = []
    msg = instance.stop_running(p, tmp_path, info_fn=lambda pid: ("C:\\Windows\\notepad.exe", "notepad"),
                                kill_fn=killed.append)
    assert "stale" in msg and not killed and not p.exists()


def test_stop_kills_matching_process(tmp_path):
    p = tmp_path / "v.pid"
    instance.write_pid(p, 4242)
    killed = []
    info = ("C:\\v\\pythonw.exe", f'pythonw.exe "{tmp_path}\\app.py"')
    msg = instance.stop_running(p, tmp_path, info_fn=lambda pid: info,
                                kill_fn=lambda pid: killed.append(pid) or True)
    assert killed == [4242] and "Stopped" in msg and not p.exists()


def test_redirect_std_streams_when_none(monkeypatch):
    import sys
    import app
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    app.redirect_std_streams()
    print("hello")  # must not raise
    sys.stderr.write("err\n")
