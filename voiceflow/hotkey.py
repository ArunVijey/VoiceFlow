"""Push-to-talk hotkey logic. ComboState is pure (no OS access) so it can be unit tested.

Spec forms: "right ctrl" (single key, legacy), "ctrl+windows" (any Ctrl + any Win),
or any "<mod>+<key>" pair. Names follow the `keyboard` library (left ctrl is "ctrl").
"""
import ctypes
import logging
import time
from typing import NamedTuple, Optional

log = logging.getLogger("voiceflow")

GROUPS = {
    "ctrl": {"ctrl", "left ctrl", "right ctrl"}, "control": {"ctrl", "left ctrl", "right ctrl"},
    "windows": {"windows", "left windows", "right windows"}, "win": {"windows", "left windows", "right windows"},
    "alt": {"alt", "left alt", "right alt"},
    "shift": {"shift", "left shift", "right shift"},
}
WIN_NAMES = GROUPS["windows"]
LEFT_ALIASES = {"left ctrl": {"ctrl", "left ctrl"}, "left alt": {"alt", "left alt"},
                "left shift": {"shift", "left shift"}}
# Virtual-key codes used to double-check that a key is physically down.
VK_BY_NAME = {"ctrl": 0xA2, "left ctrl": 0xA2, "right ctrl": 0xA3, "left windows": 0x5B,
              "right windows": 0x5C, "alt": 0xA4, "left alt": 0xA4, "right alt": 0xA5,
              "shift": 0xA0, "left shift": 0xA0, "right shift": 0xA1}
CTRL_WIN_VKS = (0x11, 0xA2, 0xA3, 0x5B, 0x5C)   # VK_CONTROL, L/R ctrl, L/R win
DUMMY_VK = 0xE8   # unassigned


class Action(NamedTuple):
    kind: Optional[str] = None      # None | "start" | "stop" | "cancel"
    inject_dummy: bool = False      # send a dummy key now so the Win release doesn't open Start


NOTHING = Action()


def parse_hotkey(spec: str):
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    if not 1 <= len(parts) <= 2:
        raise ValueError(f"unsupported hotkey {spec!r}: use 'key' or 'mod+key'")
    return [frozenset(GROUPS.get(p) or LEFT_ALIASES.get(p) or {p}) for p in parts]


class ComboState:
    def __init__(self, spec: str):
        self.groups = parse_hotkey(spec)
        self.held = set()          # hotkey-relevant key names currently down
        self.active = False        # recording in progress
        self.blocked = False       # another key was used; ignore until everything is released
        self.dummy_pending = False  # combo used with Win: dummy key needed on Win release

    def _in_hotkey(self, name):
        return any(name in g for g in self.groups)

    def handle(self, name, is_down: bool) -> Action:
        if name is None:
            return NOTHING
        name = name.lower()
        single = len(self.groups) == 1
        if is_down:
            if self._in_hotkey(name):
                self.held.add(name)
                if self.active or self.blocked or not all(self.held & g for g in self.groups):
                    return NOTHING
                self.active = True
                self.dummy_pending = any(g & WIN_NAMES for g in self.groups)
                return Action("start")
            if single or not (self.active or self.held):
                return NOTHING
            self.blocked = True
            if self.active:     # another shortcut: cancel, key passes through untouched
                self.active = False
                self.dummy_pending = False   # that key already keeps Windows from opening Start
                return Action("cancel")
            return NOTHING
        # key up
        if not self._in_hotkey(name):
            return NOTHING
        self.held.discard(name)
        kind = None
        if self.active and not all(self.held & g for g in self.groups):
            self.active, kind = False, "stop"
        dummy = False
        if self.dummy_pending and name in WIN_NAMES and not self.held & WIN_NAMES:
            self.dummy_pending, dummy = False, True
        if not self.held:
            self.blocked = False
            self.dummy_pending = False
        return Action(kind, dummy)

    def resync(self, is_down):
        """Drop keys we think are down but the OS says are up (e.g. after Win+L). Returns actions."""
        out = []
        for n in sorted(self.held):
            if n in VK_BY_NAME and not is_down(VK_BY_NAME[n]):
                a = self.handle(n, False)
                if a != NOTHING:
                    out.append(a)
        return out


def async_key_down(vk: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)


def wait_keys_up(get_state=None, vks=CTRL_WIN_VKS, timeout=1.5, poll=0.01,
                 sleep=time.sleep, clock=time.monotonic) -> bool:
    """Block until none of vks is physically down. Returns False (and logs) on timeout."""
    get_state = get_state or (lambda vk: ctypes.windll.user32.GetAsyncKeyState(vk))
    deadline = clock() + timeout
    while any(get_state(vk) & 0x8000 for vk in vks):
        if clock() >= deadline:
            log.warning("Ctrl/Win still held after %.1fs; pasting anyway", timeout)
            return False
        sleep(poll)
    return True


class _KBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):   # only here so the union has the right (largest) size
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _KBDINPUT), ("mi", _MOUSEINPUT)]
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_ulong), ("u", _U)]


def send_dummy_key():
    """Tap unassigned VK 0xE8 so Windows doesn't treat the coming Win release as a lone Win press."""
    arr = (_INPUT * 2)(_INPUT(1, _INPUT._U(ki=_KBDINPUT(DUMMY_VK, 0, 0, 0, 0))),
                       _INPUT(1, _INPUT._U(ki=_KBDINPUT(DUMMY_VK, 0, 2, 0, 0))))
    ctypes.windll.user32.SendInput(2, arr, ctypes.sizeof(_INPUT))
