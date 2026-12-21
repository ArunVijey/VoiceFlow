"""VoiceFlow: hold a hotkey, speak, release - the transcript is pasted into the focused app."""
import argparse
import logging
import math
import os
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

import numpy as np

import config as cfgmod
import instance
from hotkey import ComboState, VK_BY_NAME, async_key_down, send_dummy_key
from postprocess import Cleanup, postprocess
from recorder import Recorder, SAMPLE_RATE, is_too_short

log = logging.getLogger("voiceflow")


def setup_logging(console=False):
    log.setLevel(logging.INFO)
    h = RotatingFileHandler(cfgmod.LOG_PATH, maxBytes=512_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    if console:
        log.addHandler(logging.StreamHandler())


class _LogStream:
    """File-like object that sends writes to the log (pythonw has no stdout/stderr)."""

    def __init__(self, level):
        self.level, self._buf = level, ""

    def write(self, s):
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                log.log(self.level, line.rstrip())
        return len(s)

    def flush(self):
        pass

    def isatty(self):
        return False


def redirect_std_streams():
    """Under pythonw sys.stdout/stderr are None; route them to the log so prints never crash."""
    if sys.stdout is None:
        sys.stdout = _LogStream(logging.INFO)
    if sys.stderr is None:
        sys.stderr = _LogStream(logging.ERROR)


def beep(freq, ms=70):
    """Short soft beep (quiet because it is just a brief low-volume tone)."""
    try:
        import sounddevice as sd
        t = np.arange(int(SAMPLE_RATE * ms / 1000)) / SAMPLE_RATE
        env = np.minimum(1, np.minimum(t, t[-1] - t) * 200)
        sd.play((0.08 * env * np.sin(2 * math.pi * freq * t)).astype("float32"), SAMPLE_RATE)
    except Exception:
        log.debug("beep failed", exc_info=True)


# Overlay-only outcomes map back to the tray's three colours.
TRAY_STATES = {"done": "idle", "empty": "idle", "error": "idle"}


class App:
    def __init__(self, cfg, transcriber, recorder=None, tray=None, paste=None, overlay=None):
        self.cfg, self.transcriber = cfg, transcriber
        self.recorder = recorder or Recorder()
        self.tray = tray
        self.overlay = overlay   # anything with a thread-safe set_state(); None = disabled
        self.paste = paste
        self.cleanup = Cleanup()
        self.recording = False

    def shutdown(self, unhook=None):
        """Unhook the keyboard and stop any active recording. Safe to call twice."""
        if getattr(self, "_down", False):
            return
        self._down = True
        self.recording = False
        for step in (unhook, self.recorder.stop, lambda: self.cleanup.enable(False)):
            try:
                if step:
                    step()
            except Exception:
                log.debug("shutdown step failed", exc_info=True)

    def _state(self, s):
        """s: idle | recording | busy | done | empty | error. Both sinks are thread-safe."""
        if self.tray:
            self.tray.set_state(TRAY_STATES.get(s, s))
        if self.overlay:
            self.overlay.set_state(s)

    def on_press(self, _event=None):
        if self.recording:   # ignore key auto-repeat
            return
        self.recording = True
        try:
            self.recorder.start()
        except Exception:
            self.recording = False
            log.exception("Could not start recording")
            return
        self._state("recording")
        if self.cfg["beep"]:
            beep(880)

    def on_release(self, _event=None):
        if not self.recording:
            return
        self.recording = False
        audio = self.recorder.stop()
        if self.cfg["beep"]:
            beep(660)
        if is_too_short(audio, self.cfg["min_duration"]):
            log.info("Clip too short, ignored")
            self._state("idle")
            return
        self._state("busy")
        threading.Thread(target=self._process, args=(audio,), daemon=True).start()

    def on_cancel(self, _event=None):
        """Another shortcut used the hotkey keys: drop the recording silently."""
        if not self.recording:
            return
        self.recording = False
        try:
            self.recorder.stop()
        except Exception:
            log.debug("recorder.stop failed on cancel", exc_info=True)
        log.info("Recording cancelled (hotkey keys used for another shortcut)")
        self._state("idle")

    def _process(self, audio):
        result = "error"
        try:
            text = postprocess(self.transcriber.transcribe(audio), self.cleanup)
            if getattr(self, "_down", False):
                return
            if text.strip():
                self.paste(text)
                result = "done"
            else:
                result = "empty"
        except Exception:
            log.exception("Transcription/paste failed")
        finally:
            self._state(result)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true", help="load model, register hotkey, exit")
    ap.add_argument("--demo-overlay", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    setup_logging(console=args.selftest or args.demo_overlay)
    redirect_std_streams()
    if args.demo_overlay:
        return _demo_overlay()
    cfg = cfgmod.load_config()

    if not args.selftest:
        if not instance.acquire_single_instance():
            log.info("Another VoiceFlow instance is already running; exiting.")
            return 0
        instance.write_pid()
        log.info("VoiceFlow started (PID %d)", os.getpid())
        try:
            return _run(args, cfg)
        finally:
            instance.remove_pid(only_if_pid=os.getpid())
            log.info("VoiceFlow exited cleanly")
            logging.shutdown()
    return _run(args, cfg)


def _demo_overlay():
    """Dev flag: show the pill cycling recording (fake levels) -> transcribing -> done, then exit."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from overlay import make_overlay
    qapp = QApplication(sys.argv)
    t0 = time.perf_counter()

    def fake_level():   # speech-like bursts
        t = time.perf_counter() - t0
        return 0.02 + 0.07 * abs(math.sin(t * 2.3)) * (0.6 + 0.4 * math.sin(t * 7.1))

    ov = make_overlay(fake_level)
    QTimer.singleShot(300, lambda: ov.set_state("recording"))
    QTimer.singleShot(4300, lambda: ov.set_state("busy"))
    QTimer.singleShot(8300, lambda: ov.set_state("done"))
    QTimer.singleShot(9000, qapp.quit)
    qapp.exec()
    return 0


def hotkey_label(spec):
    return "Ctrl+Win" if spec.replace(" ", "").lower() in ("ctrl+windows", "ctrl+win") else spec


def make_hook(app, state, is_down=async_key_down, inject=send_dummy_key):
    """Build the global key callback. Runs in the keyboard hook thread; must stay quick."""
    def dispatch(act):
        if act.inject_dummy:
            try:
                inject()
            except Exception:
                log.exception("dummy key injection failed")
        if act.kind == "start":
            app.on_press()
        elif act.kind == "stop":
            app.on_release()
        elif act.kind == "cancel":
            app.on_cancel()

    def hook(event):
        try:
            name = (event.name or "").lower() or None
            cur = VK_BY_NAME.get(name)   # the event itself is not yet reflected in GetAsyncKeyState
            for act in state.resync(lambda vk: vk == cur or is_down(vk)):
                dispatch(act)
            dispatch(state.handle(name, event.event_type == "down"))
        except Exception:
            log.exception("hotkey handler error")
    return hook


def _run(args, cfg):
    if args.selftest:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # nothing is ever shown
    from transcriber import Transcriber   # imported late: sets up CUDA DLL paths
    import keyboard
    from paster import paste_text
    from PySide6.QtWidgets import QApplication
    from overlay import make_overlay
    from tray import Tray

    log.info("Loading model %s ...", cfg["model"])
    tr = Transcriber(cfg["model"], cfg["device"], cfg["compute_type"],
                     cfg["language"], cfg["initial_prompt"])
    qapp = QApplication(sys.argv)          # Qt owns the main thread from here on
    qapp.setQuitOnLastWindowClosed(False)
    app = App(cfg, tr, paste=paste_text)
    if cfg["overlay"]:
        app.overlay = make_overlay(lambda: app.recorder.level)   # created hidden

    label = hotkey_label(cfg["hotkey"])
    keyboard.hook(make_hook(app, ComboState(cfg["hotkey"])))   # never suppresses: keys pass through
    log.info("Hotkey hook registered: hold %s to talk (device=%s)", label, tr.device)

    if args.selftest:
        print(f"SELFTEST OK device={tr.device} compute_type={tr.compute_type} hotkey={cfg['hotkey']} "
              f"overlay={'on' if app.overlay else 'off'} qt={qapp.platformName()}")
        keyboard.unhook_all()
        return 0

    def quit_app():
        app.shutdown(keyboard.unhook_all)
        qapp.quit()

    tray = Tray(cfgmod.CONFIG_PATH, on_quit=quit_app, hint=f"hold {label}",
                cleanup=app.cleanup, enabled=cfg["cleanup"])
    app.cleanup.enable(cfg["cleanup"])
    app.tray = tray
    tray.show()
    qapp.exec()                            # blocks on the main thread
    tray.hide()
    app.shutdown(keyboard.unhook_all)      # idempotent; covers Qt exiting by other means
    return 0


if __name__ == "__main__":
    code = main()
    logging.shutdown()
    for _s in (sys.stdout, sys.stderr):
        try:
            _s.flush()
        except Exception:
            pass
    # Hard exit after cleanup so no CUDA/audio/keyboard thread can keep the process alive.
    os._exit(code or 0)
