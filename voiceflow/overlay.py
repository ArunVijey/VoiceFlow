"""Floating, never-activating "pill" overlay that shows recording / transcribing state.

OverlayModel is pure Python (no Qt) so the level->height mapping and state transitions can be
unit-tested without a display. OverlayWidget is the PySide6 view; it must only be touched on the Qt
main thread. Other threads call OverlayWidget.set_state(), which just emits a (queued) signal.
"""
import math
import time

N_BARS = 12
PILL_W, PILL_H = 160, 48
BOTTOM_MARGIN = 60          # px between pill and the bottom of the work area (above the taskbar)
FADE_SECONDS = 0.15
HOLD_SECONDS = 0.55         # how long the dimmed "error / empty" state stays before fading out
BAR_W, BAR_GAP = 5.0, 6.0
MIN_H, MAX_H = 5.0, 32.0

# model states
HIDDEN, RECORDING, TRANSCRIBING, DIM = "hidden", "recording", "transcribing", "dim"
# names accepted by set_state()
_STATE_ALIASES = {
    "idle": HIDDEN, "done": HIDDEN, "hidden": HIDDEN,
    "recording": RECORDING,
    "busy": TRANSCRIBING, "transcribing": TRANSCRIBING,
    "empty": DIM, "error": DIM, "dim": DIM,
}


def level_to_amp(rms: float, floor_db: float = -55.0, ceil_db: float = -18.0) -> float:
    """Map a linear RMS (0..1) to a 0..1 bar amplitude on a dB scale with a gentle curve."""
    if rms <= 0:
        return 0.0
    db = 20.0 * math.log10(max(rms, 1e-9))
    x = (db - floor_db) / (ceil_db - floor_db)
    x = min(1.0, max(0.0, x))
    return x ** 0.8


def smooth(prev: float, target: float, dt: float, attack: float = 0.04, release: float = 0.18) -> float:
    """One-pole smoothing with fast attack and slower release (time constants in seconds)."""
    tau = attack if target > prev else release
    k = 1.0 - math.exp(-max(dt, 0.0) / tau)
    return prev + (target - prev) * k


def bar_targets(state: str, amp: float, t: float, n: int = N_BARS,
                min_h: float = MIN_H, max_h: float = MAX_H) -> list:
    """Target height of each bar for a state at time t (seconds)."""
    span = max_h - min_h
    out = []
    for i in range(n):
        pos = i / (n - 1) if n > 1 else 0.5
        if state == RECORDING:
            envelope = 0.55 + 0.45 * math.sin(math.pi * pos)           # centre bars a bit taller
            wobble = 0.65 + 0.35 * math.sin(t * (5.0 + 1.3 * i) + i * 1.7)  # per-bar variation
            h = min_h + span * min(1.0, amp * envelope * wobble * 1.25)
        elif state == TRANSCRIBING:
            wave = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 0.9 - pos * 0.8))
            h = min_h + span * (0.12 + 0.38 * wave)
        elif state == DIM:
            h = min_h + 1.0
        else:
            h = min_h
        out.append(max(min_h, min(max_h, h)))
    return out


class OverlayModel:
    """Animation state: bar heights, opacity, and when the window may be hidden."""

    def __init__(self, n: int = N_BARS):
        self.n = n
        self.state = HIDDEN
        self.opacity = 0.0
        self.amp = 0.0
        self.heights = [MIN_H] * n
        self._hold = 0.0

    @property
    def target_opacity(self) -> float:
        return 0.0 if self.state == HIDDEN else 1.0

    @property
    def active(self) -> bool:
        """True while the animation timer needs to run (visible or fading)."""
        return self.state != HIDDEN or self.opacity > 0.0

    def set_state(self, name: str):
        new = _STATE_ALIASES.get(name, HIDDEN)
        if new == self.state:
            return
        if new == RECORDING:
            self.amp = 0.0
        self.state = new
        self._hold = HOLD_SECONDS if new == DIM else 0.0

    def tick(self, dt: float, t: float, rms: float = 0.0):
        """Advance the animation by dt seconds."""
        if self.state == RECORDING:
            self.amp = smooth(self.amp, level_to_amp(rms), dt)
        else:
            self.amp = smooth(self.amp, 0.0, dt)
        if self.state == DIM:
            self._hold -= dt
            if self._hold <= 0:
                self.state = HIDDEN
        targets = bar_targets(self.state, self.amp, t, self.n)
        k = 1.0 - math.exp(-max(dt, 0.0) / 0.05)   # bars glide toward their targets
        self.heights = [h + (g - h) * k for h, g in zip(self.heights, targets)]
        step = dt / FADE_SECONDS
        if self.opacity < self.target_opacity:
            self.opacity = min(self.target_opacity, self.opacity + step)
        elif self.opacity > self.target_opacity:
            self.opacity = max(self.target_opacity, self.opacity - step)


# ---------------------------------------------------------------- Qt view

def pill_geometry(work_area, w=PILL_W, h=PILL_H, bottom_margin=BOTTOM_MARGIN):
    """(x, y) of the pill: centred horizontally in work_area=(left, top, right, bottom)."""
    left, _top, right, bottom = work_area
    return left + (right - left - w) // 2, bottom - bottom_margin - h


def apply_win32_styles(hwnd: int):
    """Click-through, never-activating, hidden from taskbar/Alt+Tab."""
    import ctypes
    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW = 0x20, 0x80
    WS_EX_LAYERED, WS_EX_NOACTIVATE = 0x80000, 0x08000000
    user32 = ctypes.windll.user32
    user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    style = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    style |= WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_LAYERED | WS_EX_TOOLWINDOW
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style)


def make_overlay(level_fn=None):
    """Build the Qt widget class lazily so importing this module never needs PySide6."""
    from PySide6.QtCore import QRectF, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QGuiApplication, QPainter
    from PySide6.QtWidgets import QWidget

    class OverlayWidget(QWidget):
        state_requested = Signal(str)

        def __init__(self, level_fn=None):
            super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                             | Qt.WindowDoesNotAcceptFocus)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WA_NoSystemBackground, True)
            self.setFocusPolicy(Qt.NoFocus)
            self.setFixedSize(PILL_W, PILL_H)
            self.level_fn = level_fn or (lambda: 0.0)
            self.model = OverlayModel()
            self._t0 = self._last = time.perf_counter()
            self._timer = QTimer(self)
            self._timer.setTimerType(Qt.PreciseTimer)
            self._timer.setInterval(16)
            self._timer.timeout.connect(self._on_tick)
            self.state_requested.connect(self._apply_state)   # queued when emitted off-thread
            apply_win32_styles(int(self.winId()))

        def set_state(self, name: str):
            """Thread-safe: may be called from any thread."""
            self.state_requested.emit(name)

        def _apply_state(self, name: str):
            self.model.set_state(name)
            if self.model.active and not self._timer.isActive():
                self._last = time.perf_counter()
                self._place()
                self.show()
                apply_win32_styles(int(self.winId()))
                self._timer.start()

        def _place(self):
            screen = QGuiApplication.primaryScreen()
            g = screen.availableGeometry()
            x, y = pill_geometry((g.left(), g.top(), g.left() + g.width(), g.top() + g.height()))
            self.move(x, y)

        def _on_tick(self):
            now = time.perf_counter()
            dt, self._last = now - self._last, now
            try:
                rms = float(self.level_fn())
            except Exception:
                rms = 0.0
            self.model.tick(dt, now - self._t0, rms)
            if not self.model.active:
                self._timer.stop()
                self.hide()
                return
            self.update()

        def paintEvent(self, _event):
            m = self.model
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(self.rect(), Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setOpacity(max(0.0, min(1.0, m.opacity)))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(31, 28, 25, 240))
            p.drawRoundedRect(QRectF(0.5, 0.5, PILL_W - 1, PILL_H - 1), PILL_H / 2, PILL_H / 2)
            if m.state == RECORDING:
                border = QColor(217, 119, 87, 87)
                bars_color = QColor(217, 119, 87, 255)
            elif m.state == TRANSCRIBING:
                border = QColor(255, 255, 255, 41)
                bars_color = QColor(255, 255, 255, 240)
            else:
                border = QColor(244, 239, 230, 31)
                bars_color = QColor(244, 239, 230, 77)
            p.setPen(border)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, PILL_W - 1, PILL_H - 1), PILL_H / 2, PILL_H / 2)
            p.setPen(Qt.NoPen)
            p.setBrush(bars_color)
            total = m.n * BAR_W + (m.n - 1) * BAR_GAP
            x = (PILL_W - total) / 2
            for h in m.heights:
                p.drawRoundedRect(QRectF(x, (PILL_H - h) / 2, BAR_W, h), BAR_W / 2, BAR_W / 2)
                x += BAR_W + BAR_GAP
            p.end()

    return OverlayWidget(level_fn)
