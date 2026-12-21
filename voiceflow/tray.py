"""System-tray icon (QSystemTrayIcon) whose colour reflects state. Qt main thread owns it."""
import os

from PIL import Image, ImageDraw

COLORS = {"idle": (90, 160, 90), "recording": (220, 50, 50), "busy": (230, 170, 30)}


def make_icon(state: str) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, 58, 58), fill=COLORS[state] + (255,))
    d.rounded_rectangle((26, 16, 38, 38), radius=6, fill=(255, 255, 255, 255))  # mic
    d.arc((20, 24, 44, 46), 0, 180, fill=(255, 255, 255, 255), width=3)
    d.line((32, 46, 32, 52), fill=(255, 255, 255, 255), width=3)
    return img


def make_qicon(state: str):
    from PySide6.QtGui import QIcon, QImage, QPixmap
    img = make_icon(state)
    qimg = QImage(img.tobytes("raw", "RGBA"), img.width, img.height, QImage.Format_RGBA8888).copy()
    return QIcon(QPixmap.fromImage(qimg))


class Tray:
    """Create on the Qt main thread. set_state() is safe to call from any thread."""

    def __init__(self, config_path, on_quit, hint="", cleanup=None, enabled=False):
        self._hint = hint
        from PySide6.QtCore import QObject, Signal
        from PySide6.QtWidgets import QMenu, QSystemTrayIcon

        class _Bridge(QObject):
            state_changed = Signal(str)

        self._icons = {s: make_qicon(s) for s in COLORS}
        self._bridge = _Bridge()
        self._tray = QSystemTrayIcon(self._icons["idle"])
        self._tray.setToolTip(f"VoiceFlow - {hint}" if hint else "VoiceFlow")
        self._menu = QMenu()
        if cleanup:
            action = self._menu.addAction("Qwen cleanup")
            action.setCheckable(True)
            action.setChecked(enabled)
            action.toggled.connect(cleanup.enable)
            self._menu.addSeparator()
        self._menu.addAction("Open config").triggered.connect(lambda: os.startfile(str(config_path)))
        self._menu.addAction("Quit").triggered.connect(lambda: on_quit())
        self._tray.setContextMenu(self._menu)
        self._bridge.state_changed.connect(self._apply)

    def _apply(self, state: str):
        self._tray.setIcon(self._icons[state])
        self._tray.setToolTip(f"VoiceFlow - {state}" + (f" ({self._hint})" if self._hint else ""))

    def set_state(self, state: str):
        self._bridge.state_changed.emit(state)   # queued onto the main thread

    def show(self):
        self._tray.show()

    def hide(self):
        self._tray.hide()
