"""faster-whisper wrapper with CUDA -> CPU fallback."""
import logging
import os
import sys
import time

log = logging.getLogger("voiceflow")


def _add_cuda_dll_dirs():
    """Make pip-installed cuBLAS/cuDNN DLLs findable (Windows)."""
    if sys.platform != "win32":
        return
    for base in sys.path:
        nv = os.path.join(base, "nvidia")
        if not os.path.isdir(nv):
            continue
        for pkg in os.listdir(nv):
            b = os.path.join(nv, pkg, "bin")
            if os.path.isdir(b):
                os.add_dll_directory(b)
                os.environ["PATH"] = b + os.pathsep + os.environ.get("PATH", "")


_add_cuda_dll_dirs()
from faster_whisper import WhisperModel  # noqa: E402  (must come after DLL dirs)


class Transcriber:
    def __init__(self, model="large-v3-turbo", device="cuda", compute_type="float16",
                 language="auto", initial_prompt=""):
        self.language = None if language in ("", "auto", None) else language
        self.initial_prompt = initial_prompt or None
        self.model_name = model
        self.device = device
        self.compute_type = compute_type
        try:
            self._load(device, compute_type)
            if device == "cuda":  # CUDA errors often only surface on first inference
                import numpy as np
                self._run(np.zeros(16000, dtype="float32"))
        except Exception as e:
            if device == "cpu":
                raise
            log.warning("CUDA failed (%s: %s). Falling back to CPU int8 - expect slower transcription.",
                        type(e).__name__, e)
            self.device, self.compute_type = "cpu", "int8"
            self._load("cpu", "int8")
        log.info("Model %s ready on %s (%s)", model, self.device, self.compute_type)

    def _load(self, device, compute_type):
        self.model = WhisperModel(self.model_name, device=device, compute_type=compute_type)

    def _run(self, audio):
        segments, _info = self.model.transcribe(
            audio, language=self.language, initial_prompt=self.initial_prompt,
            vad_filter=True, beam_size=5)
        return " ".join(s.text.strip() for s in segments).strip()

    def transcribe(self, audio) -> str:
        t = time.perf_counter()
        text = self._run(audio)
        log.info("Transcribed %.1fs audio in %.2fs: %r", len(audio) / 16000,
                 time.perf_counter() - t, text)
        return text
