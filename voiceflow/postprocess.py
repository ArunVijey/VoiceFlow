"""Optional local Qwen cleanup. One runner per enabled session."""
import ctypes
import hashlib
from http.client import HTTPConnection
import json
import logging
import os
from pathlib import Path
import secrets
import socket
import subprocess
import threading
import time

APP = Path(__file__).resolve().parent
BASE = APP.parent / "vf_cpu_trial"
HOST = "127.0.0.1"
FROZEN = "1957a69b52bc0bfcb77ad385863b1d4b59972503221b3f73c7fdf9c3f0f7906c"
log = logging.getLogger("voiceflow")


def prefix():
    data = json.loads((BASE / "cuda_v3_frozen.json").read_text(encoding="utf8"))
    prompt = {k: data[k] for k in ("system_prompt", "few_shot")}
    encoded = json.dumps(prompt, ensure_ascii=False, sort_keys=True).encode()
    if hashlib.sha256(encoded).hexdigest() != FROZEN:
        raise ValueError("Unexpected cleanup prompt")
    messages = [dict(role="system", content=prompt["system_prompt"])]
    for raw, clean in prompt["few_shot"]:
        messages.extend([user_message(raw), dict(role="assistant", content=clean)])
    return messages


def user_message(text):
    return dict(role="user", content=f"<transcript>\n{text}\n</transcript>")


def own_runner(proc):
    """Kill the server when Windows closes our last job handle, even on forced exit."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = ctypes.c_void_p
    kernel.CreateJobObjectW.restype = handle
    job = handle(kernel.CreateJobObjectW(None, None))
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION on Win64. LimitFlags follows two LARGE_INTEGERs.
        limits = ctypes.create_string_buffer(144)
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000  # KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not kernel.AssignProcessToJobObject(job, handle(int(proc._handle))):
            raise ctypes.WinError(ctypes.get_last_error())
        return lambda: kernel.CloseHandle(job)
    except Exception:
        kernel.CloseHandle(job)
        raise


class Runner:
    def __init__(self):
        self.ready = threading.Event()
        self.stopped = threading.Event()
        self.key = secrets.token_hex(32)
        self.busy = threading.Lock()

    def request(self, path, body=None, timeout=1):
        conn = HTTPConnection(HOST, self.port, timeout=timeout)
        try:
            conn.request("GET" if body is None else "POST", path,
                         None if body is None else json.dumps(body),
                         {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise OSError(response.status)
            return json.loads(response.read(65536))
        finally:
            conn.close()

    def run(self):
        proc = close_job = None
        try:
            self.messages = prefix()
            with socket.socket() as sock:
                sock.bind((HOST, 0))
                self.port = sock.getsockname()[1]
            env = os.environ.copy()
            env["LLAMA_API_KEY"] = self.key
            env["PATH"] = os.pathsep.join([str(BASE / "lib/nvidia/cuda_runtime/bin"),
                                          str(APP / ".venv/Lib/site-packages/nvidia/cublas/bin"),
                                          env.get("PATH", "")])
            if self.stopped.is_set():
                return
            proc = subprocess.Popen(
                [BASE / "gpu/llama-server.exe", "-m", "1.5.gguf", "-ngl", "99",
                 "-t", "8", "-tb", "8", "-c", "8192", "-np", "1", "--offline",
                 "--no-context-shift", "--no-webui", "--host", HOST, "--port", str(self.port)],
                cwd=BASE, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW |
                subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            close_job = own_runner(proc)
            deadline = time.monotonic() + 60
            while not self.stopped.is_set():
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Startup failed")
                try:
                    if self.request("/health").get("status") == "ok":
                        break
                except OSError:
                    pass
                self.stopped.wait(.15)
            if self.stopped.is_set():
                return
            self.ready.set()
            log.info("Qwen cleanup ready (PID %d)", proc.pid)
            while not self.stopped.wait(.25):
                if proc.poll() is not None:
                    raise RuntimeError("Runner exited")
        except Exception as exc:
            log.warning("Cleanup unavailable (%s), using raw transcripts", type(exc).__name__)
        finally:
            self.ready.clear()
            if close_job:
                close_job()
            if proc:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()

    def clean(self, text):
        if not self.ready.is_set() or self.stopped.is_set() or not text.strip():
            return text
        size = len(text.encode())
        if size > 6000 or not self.busy.acquire(False):
            return text
        try:
            budget = min(3000, max(160, size // 2 + 80))
            body = dict(messages=self.messages + [user_message(text)], temperature=0,
                        cache_prompt=False, max_tokens=budget)
            result = self.request("/v1/chat/completions", body, timeout=min(15, 2 + size / 300))
            choice = result["choices"][0]
            clean = choice["message"]["content"].strip()
            if (self.stopped.is_set() or choice["finish_reason"] != "stop" or not clean
                    or result.get("truncated") or result.get("usage", {}).get("completion_tokens", 0) >= budget
                    or len(clean) > len(text) * 2 + 32 or (size > 150 and len(clean) < len(text) * .6)):
                return text
            return clean
        finally:
            self.busy.release()


class Cleanup:
    def __init__(self):
        self.runner = self.thread = None

    def enable(self, enabled):
        if enabled and self.runner is None:
            self.runner = Runner()
            self.thread = threading.Thread(target=self.runner.run, daemon=True)
            self.thread.start()
        elif not enabled and self.runner:
            self.runner.stopped.set()
            self.runner = None
            self.thread.join(timeout=2)


def postprocess(text, cleanup=None):
    try:
        runner = cleanup.runner if cleanup else None
        return runner.clean(text) if runner else text
    except Exception as exc:
        log.warning("Cleanup skipped (%s)", type(exc).__name__)
        return text
