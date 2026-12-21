import numpy as np

import config
from app import App
from paster import finalize, paste_text
from postprocess import postprocess
from recorder import is_too_short


def test_config_defaults_created(tmp_path):
    p = tmp_path / "config.toml"
    cfg = config.load_config(p)
    assert p.exists()
    assert cfg == config.DEFAULTS
    assert cfg["hotkey"] == "ctrl+windows" and cfg["device"] == "cuda"


def test_config_override_and_partial(tmp_path):
    p = tmp_path / "config.toml"
    p.write_text('hotkey = "f9"\nbeep = false\nmin_duration = 0.5\n', encoding="utf-8")
    cfg = config.load_config(p)
    assert cfg["hotkey"] == "f9" and cfg["beep"] is False and cfg["min_duration"] == 0.5
    assert cfg["model"] == "large-v3-turbo"  # untouched default


def test_paste_order_and_restore():
    calls = []
    paste_text("  hello world \n",
               copy=lambda t: calls.append(("copy", t)),
               paste=lambda: "OLD",
               send=lambda k: calls.append(("send", k)),
               sleep=lambda s: None)
    assert calls == [("copy", "hello world "), ("send", "ctrl+v"), ("copy", "OLD")]


def test_paste_empty_does_nothing():
    calls = []
    paste_text("   ", copy=calls.append, paste=lambda: "x", send=calls.append, sleep=lambda s: None)
    assert calls == []
    assert finalize(" hi ") == "hi "


def test_short_clip_rejection():
    assert is_too_short(np.zeros(int(16000 * 0.1), dtype="float32"), 0.3)
    assert is_too_short(np.zeros(0, dtype="float32"), 0.3)
    assert not is_too_short(np.zeros(int(16000 * 0.5), dtype="float32"), 0.3)


def test_app_ignores_short_clip_and_processes_long():
    class Rec:
        def __init__(self, n): self.n = n
        def start(self): pass
        def stop(self): return np.zeros(self.n, dtype="float32")

    class Tr:
        def __init__(self): self.called = False
        def transcribe(self, a): self.called = True; return "hi"

    cfg = {**config.DEFAULTS, "beep": False}
    tr = Tr()
    app = App(cfg, tr, recorder=Rec(1600), paste=lambda t: None)
    app.on_press(); app.on_release()
    assert not tr.called

    pasted = []
    app = App(cfg, tr, recorder=Rec(16000), paste=pasted.append)
    app.on_press(); app.on_release()
    for _ in range(100):
        if pasted: break
        import time; time.sleep(0.02)
    assert pasted == ["hi"]


def test_postprocess_passthrough():
    assert postprocess("  Some Text. ") == "  Some Text. "
