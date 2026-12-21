import numpy as np

import overlay as ov
from overlay import OverlayModel
from recorder import rms_of


def test_level_to_amp_mapping():
    assert ov.level_to_amp(0.0) == 0.0
    assert ov.level_to_amp(1e-5) == 0.0            # below the noise floor
    assert ov.level_to_amp(1.0) == 1.0             # clipped at the top
    quiet, normal, loud = (ov.level_to_amp(x) for x in (0.003, 0.03, 0.2))
    assert 0 < quiet < normal < loud <= 1


def test_silent_bars_sit_at_minimum_and_loud_bars_grow():
    silent = ov.bar_targets(ov.RECORDING, 0.0, 1.0)
    assert silent == [ov.MIN_H] * ov.N_BARS
    loud = ov.bar_targets(ov.RECORDING, 1.0, 1.0)
    assert max(loud) > 0.7 * ov.MAX_H
    assert all(ov.MIN_H <= h <= ov.MAX_H for h in loud)
    assert len(set(round(h, 3) for h in loud)) > 3  # per-bar variation


def test_transcribing_wave_moves():
    a = ov.bar_targets(ov.TRANSCRIBING, 0.0, 0.0)
    b = ov.bar_targets(ov.TRANSCRIBING, 0.0, 0.4)
    assert a != b and all(ov.MIN_H < h < ov.MAX_H for h in a)


def test_smoothing_attack_faster_than_release():
    up = ov.smooth(0.0, 1.0, 0.016)
    down = 1.0 - ov.smooth(1.0, 0.0, 0.016)
    assert up > down > 0


def run(m, seconds, rms=0.0, dt=1 / 60, t=0.0):
    for _ in range(int(seconds / dt)):
        t += dt
        m.tick(dt, t, rms)
    return t


def test_state_transitions_and_fade():
    m = OverlayModel()
    assert not m.active and m.opacity == 0
    m.set_state("recording")
    assert m.active
    t = run(m, 0.2, rms=0.1)
    assert m.opacity == 1.0 and max(m.heights) > ov.MIN_H * 2
    m.set_state("busy")
    assert m.state == ov.TRANSCRIBING
    t = run(m, 1.0, t=t)
    assert m.amp < 0.05 and m.opacity == 1.0
    m.set_state("done")
    run(m, 0.05, t=t)
    assert m.active and 0 < m.opacity < 1          # mid fade-out
    run(m, 0.2, t=t)
    assert not m.active and m.opacity == 0         # timer may stop now


def test_error_and_empty_dim_then_fade():
    for name in ("error", "empty"):
        m = OverlayModel()
        m.set_state("busy")
        run(m, 0.3)
        m.set_state(name)
        assert m.state == ov.DIM
        run(m, 0.3)
        assert m.state == ov.DIM and m.opacity == 1.0   # held briefly
        run(m, 0.6)
        assert not m.active


def test_idle_stays_inactive():
    m = OverlayModel()
    m.set_state("idle")
    run(m, 0.2)
    assert not m.active


def test_pill_geometry_centred_above_taskbar():
    x, y = ov.pill_geometry((0, 0, 1920, 1040))
    assert x == (1920 - ov.PILL_W) // 2
    assert y == 1040 - 60 - ov.PILL_H
    x2, _ = ov.pill_geometry((1920, 0, 3840, 1080))
    assert x2 == 1920 + (1920 - ov.PILL_W) // 2


def test_rms_of():
    assert rms_of(np.zeros(0, dtype="float32")) == 0.0
    assert abs(rms_of(np.full(100, 0.5, dtype="float32")) - 0.5) < 1e-6


def test_app_sends_overlay_states():
    import config
    from app import App

    class Rec:
        level = 0.0
        def start(self): pass
        def stop(self): return np.zeros(16000, dtype="float32")

    class Tr:
        def __init__(self, text): self.text = text
        def transcribe(self, a): return self.text

    for text, final in (("hi", "done"), ("  ", "empty")):
        seen, tray = [], []

        class Sink:
            def __init__(self, l): self.l = l
            def set_state(self, s): self.l.append(s)

        app = App({**config.DEFAULTS, "beep": False}, Tr(text), recorder=Rec(),
                  paste=lambda t: None, tray=Sink(tray), overlay=Sink(seen))
        app.on_press(); app.on_release()
        import time
        for _ in range(100):
            if len(seen) >= 3: break
            time.sleep(0.02)
        assert seen == ["recording", "busy", final]
        assert tray == ["recording", "busy", "idle"]   # tray never sees overlay-only states


def test_app_error_state():
    import config
    from app import App

    class Rec:
        def start(self): pass
        def stop(self): return np.zeros(16000, dtype="float32")

    class Bad:
        def transcribe(self, a): raise RuntimeError("boom")

    seen = []

    class Sink:
        def set_state(self, s): seen.append(s)

    app = App({**config.DEFAULTS, "beep": False}, Bad(), recorder=Rec(), paste=lambda t: None,
              overlay=Sink())
    app.on_press(); app.on_release()
    import time
    for _ in range(100):
        if len(seen) >= 3: break
        time.sleep(0.02)
    assert seen[-1] == "error"
