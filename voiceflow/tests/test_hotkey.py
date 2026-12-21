from types import SimpleNamespace

from app import App, make_hook
from hotkey import ComboState, Action, wait_keys_up, CTRL_WIN_VKS
import config


def run(spec, seq):
    """seq of ('lctrl','d') style tuples -> list of (kind, dummy) for non-empty results."""
    names = {"lctrl": "ctrl", "rctrl": "right ctrl", "lwin": "left windows", "rwin": "right windows"}
    s, out = ComboState(spec), []
    for key, ud in seq:
        a = s.handle(names.get(key, key), ud == "d")
        out.append(tuple(a))
    return out


N = (None, False)


def test_ctrl_then_win_start_and_stop_with_dummy():
    assert run("ctrl+windows", [("lctrl", "d"), ("lwin", "d"), ("lwin", "u"), ("lctrl", "u")]) == [
        N, ("start", False), ("stop", True), N]


def test_win_then_ctrl_stop_on_ctrl_release_dummy_on_win_release():
    assert run("ctrl+windows", [("lwin", "d"), ("lctrl", "d"), ("lctrl", "u"), ("lwin", "u")]) == [
        N, ("start", False), ("stop", False), (None, True)]


def test_auto_repeat_does_not_restart():
    r = run("ctrl+windows", [("lctrl", "d"), ("lwin", "d")] + [("lwin", "d"), ("lctrl", "d")] * 5 + [("lwin", "u")])
    assert [x[0] for x in r].count("start") == 1 and r[-1] == ("stop", True)


def test_cancel_on_other_key_passes_through_and_no_restart():
    s = ComboState("ctrl+windows")
    s.handle("ctrl", True)
    assert s.handle("left windows", True).kind == "start"
    assert s.handle("left", True) == Action("cancel", False)      # nothing suppressed: just observed
    assert s.handle("left", True) == Action()                      # repeat of the other key
    assert s.handle("left", False) == Action()
    assert s.handle("ctrl", False) == Action()                     # no stop: already cancelled
    assert s.handle("left windows", False) == Action()             # no dummy after cancel
    # fresh press works again
    s.handle("ctrl", True)
    assert s.handle("left windows", True).kind == "start"


def test_shift_b_and_d_cancel():
    for other in ("d", "shift", "b"):
        s = ComboState("ctrl+windows")
        s.handle("left windows", True); s.handle("right ctrl", True)
        assert s.handle(other, True).kind == "cancel"


def test_win_alone_and_ctrl_alone_do_nothing():
    assert run("ctrl+windows", [("lwin", "d"), ("lwin", "u")]) == [N, N]
    assert run("ctrl+windows", [("lctrl", "d"), ("lctrl", "u")]) == [N, N]
    assert run("ctrl+windows", [("rwin", "d"), ("rwin", "u"), ("rctrl", "d"), ("rctrl", "u")]) == [N] * 4


def test_win_plus_other_key_then_ctrl_does_not_start():
    s = ComboState("ctrl+windows")
    s.handle("left windows", True)
    assert s.handle("e", True) == Action()
    assert s.handle("ctrl", True) == Action()
    s.handle("e", False); s.handle("ctrl", False)
    assert s.handle("left windows", False) == Action()             # Win+E: no dummy


def test_right_hand_variants():
    assert run("ctrl+windows", [("rctrl", "d"), ("rwin", "d"), ("rwin", "u")]) == [N, ("start", False), ("stop", True)]
    assert run("ctrl+windows", [("rwin", "d"), ("lctrl", "d"), ("lctrl", "u"), ("rwin", "u")]) == [
        N, ("start", False), ("stop", False), (None, True)]
    # mixed: left ctrl + right win, release ctrl first
    assert run("ctrl+windows", [("lctrl", "d"), ("rwin", "d"), ("lctrl", "u")])[-1] == ("stop", False)


def test_both_win_keys_dummy_only_after_last_win_up():
    s = ComboState("ctrl+windows")
    for k in ("ctrl", "left windows", "right windows"):
        s.handle(k, True)
    assert s.handle("left windows", False) == Action()             # still holds right win + ctrl
    assert s.handle("right windows", False) == Action("stop", True)


def test_legacy_single_key():
    s = ComboState("right ctrl")
    assert s.handle("right ctrl", True) == Action("start")
    assert s.handle("right ctrl", True) == Action()                # repeat
    assert s.handle("a", True) == Action()                         # other keys never cancel
    assert s.handle("right ctrl", False) == Action("stop")
    assert s.handle("ctrl", True) == Action()                      # left ctrl is not the hotkey
    assert ComboState("f9").handle("f9", True).kind == "start"


def test_generic_mod_key_combo_no_dummy():
    s = ComboState("ctrl+f9")
    s.handle("right ctrl", True)
    assert s.handle("f9", True) == Action("start")
    assert s.handle("f9", False) == Action("stop")


def test_resync_drops_stuck_win_after_lock():
    s = ComboState("ctrl+windows")
    s.handle("ctrl", True); s.handle("left windows", True)
    acts = s.resync(lambda vk: vk != 0x5B)    # OS says Win is up
    assert acts == [Action("stop", True)]


def test_hook_wires_actions():
    calls = []
    app = SimpleNamespace(on_press=lambda: calls.append("press"), on_release=lambda: calls.append("release"),
                          on_cancel=lambda: calls.append("cancel"))
    held = set()
    hook = make_hook(app, ComboState("ctrl+windows"), is_down=lambda vk: vk in held,
                     inject=lambda: calls.append("dummy"))
    ev = lambda n, t: SimpleNamespace(name=n, event_type=t)
    held.add(0xA2); hook(ev("ctrl", "down"))
    held.add(0x5B); hook(ev("left windows", "down"))
    held.discard(0x5B); hook(ev("left windows", "up"))
    assert calls == ["press", "dummy", "release"]


def test_app_cancel_is_silent():
    class Rec:
        stopped = 0
        def start(self): pass
        def stop(self): Rec.stopped += 1
    states, pasted = [], []
    app = App({**config.DEFAULTS, "beep": False}, object(), recorder=Rec(), paste=pasted.append,
              overlay=SimpleNamespace(set_state=states.append))
    app.on_press(); app.on_cancel()
    assert not app.recording and states == ["recording", "idle"] and pasted == [] and Rec.stopped == 1
    app.on_release()   # must be a no-op
    assert states == ["recording", "idle"]


# --- wait_keys_up ---
class Clock:
    def __init__(self): self.t = 0.0
    def now(self): return self.t
    def sleep(self, s): self.t += s


def test_wait_returns_immediately_when_up():
    c = Clock()
    assert wait_keys_up(lambda vk: 0, sleep=c.sleep, clock=c.now) is True
    assert c.t == 0


def test_wait_polls_until_released():
    c = Clock()
    down = {0x5B: 0x8001}
    def gs(vk):
        if c.t >= 0.3:
            down.clear()
        return down.get(vk, 0)
    assert wait_keys_up(gs, sleep=c.sleep, clock=c.now, poll=0.1) is True
    assert 0.3 <= c.t < 1.5


def test_wait_times_out_and_logs(caplog):
    c = Clock()
    import logging
    with caplog.at_level(logging.WARNING, logger="voiceflow"):
        assert wait_keys_up(lambda vk: 0x8000 if vk == 0xA3 else 0, sleep=c.sleep, clock=c.now) is False
    assert 1.5 <= c.t < 1.6
    assert "pasting anyway" in caplog.text


def test_paste_waits_before_sending():
    from paster import paste_text
    calls = []
    paste_text("hi", copy=lambda t: calls.append("copy"), paste=lambda: "", send=lambda k: calls.append("send"),
               sleep=lambda s: None, wait_up=lambda: calls.append("wait"))
    assert calls == ["copy", "wait", "send", "copy"]
    assert set(CTRL_WIN_VKS) >= {0x5B, 0x5C, 0xA2, 0xA3}
