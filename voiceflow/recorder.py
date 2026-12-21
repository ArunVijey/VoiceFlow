"""Microphone recording: 16 kHz mono float32 via sounddevice."""
import threading

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000


def is_too_short(audio: np.ndarray, min_duration: float) -> bool:
    return audio is None or len(audio) / SAMPLE_RATE < min_duration


def rms_of(block: np.ndarray) -> float:
    """Root-mean-square level of an audio block (0 for an empty block)."""
    if block is None or len(block) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(block, dtype=np.float64))))


class Recorder:
    def __init__(self):
        self._chunks = []
        self._stream = None
        self._lock = threading.Lock()
        self.level = 0.0   # latest block RMS; written by the audio thread, read by the UI (atomic float)

    def _callback(self, indata, frames, time_info, status):
        block = indata[:, 0].copy()
        self._chunks.append(block)
        self.level = rms_of(block)

    def start(self):
        with self._lock:
            if self._stream is not None:
                return
            self._chunks = []
            self._stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                                          dtype="float32", callback=self._callback)
            self._stream.start()

    def stop(self) -> np.ndarray:
        with self._lock:
            stream, self._stream = self._stream, None
        if stream is not None:
            stream.stop()
            stream.close()
        self.level = 0.0
        if not self._chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._chunks).astype(np.float32)
