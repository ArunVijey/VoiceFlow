"""Single-instance lock (named mutex), PID file, and safe stop helper.

`python instance.py --stop` (used by stop.bat) stops only the running VoiceFlow process.
"""
import ctypes
import os
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PID_PATH = APP_DIR / "voiceflow.pid"
MUTEX_NAME = "Local\\VoiceFlow_SingleInstance"
ERROR_ALREADY_EXISTS = 183

_mutex_handle = None  # kept alive for the life of the process


def acquire_single_instance(name: str = MUTEX_NAME) -> bool:
    """Take the named mutex. Returns False if another instance already holds it."""
    global _mutex_handle
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k32.CreateMutexW(None, False, name)
    err = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(err)
    if err == ERROR_ALREADY_EXISTS:
        k32.CloseHandle(handle)
        return False
    _mutex_handle = handle
    return True


def write_pid(path: Path = PID_PATH, pid: int = None) -> None:
    Path(path).write_text(str(os.getpid() if pid is None else pid), encoding="ascii")


def read_pid(path: Path = PID_PATH):
    try:
        return int(Path(path).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def remove_pid(path: Path = PID_PATH, only_if_pid: int = None) -> None:
    """Delete the PID file. With only_if_pid, delete it only if it still names that PID."""
    if only_if_pid is not None and read_pid(path) != only_if_pid:
        return
    try:
        Path(path).unlink()
    except OSError:
        pass


def process_info(pid: int):
    """Return (image_path, command_line) for pid, or None if no such process."""
    ps = (f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}'; "
          "if ($p) { $p.ExecutablePath; $p.CommandLine }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                             capture_output=True, text=True, timeout=30,
                             creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[0].strip(), (lines[1].strip() if len(lines) > 1 else "")


def is_voiceflow_process(info, app_dir: Path = APP_DIR) -> bool:
    """True if info (image, cmdline) is a python/pythonw running this app's app.py."""
    if not info:
        return False
    image, cmdline = info
    if Path(image).name.lower() not in ("python.exe", "pythonw.exe"):
        return False
    return str(Path(app_dir) / "app.py").lower() in cmdline.replace('"', "").lower()


def stop_running(pid_path: Path = PID_PATH, app_dir: Path = APP_DIR, info_fn=process_info,
                 kill_fn=None) -> str:
    """Stop the VoiceFlow named in the PID file. Returns a human-readable result."""
    pid = read_pid(pid_path)
    if pid is None:
        return "VoiceFlow is not running (no PID file)."
    info = info_fn(pid)
    if not is_voiceflow_process(info, app_dir):
        remove_pid(pid_path)
        return f"VoiceFlow is not running (removed stale PID file for PID {pid})."
    if kill_fn is None:
        def kill_fn(p):
            return subprocess.run(["taskkill", "/PID", str(p), "/F", "/T"],
                                  capture_output=True).returncode == 0
    if not kill_fn(pid):
        return f"Found VoiceFlow (PID {pid}) but could not stop it."
    remove_pid(pid_path)
    return f"Stopped VoiceFlow (PID {pid})."


if __name__ == "__main__":
    if "--stop" in sys.argv:
        print(stop_running())
    else:
        print("usage: python instance.py --stop")
