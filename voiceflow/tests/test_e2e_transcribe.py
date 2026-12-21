import re
import subprocess
import time
import wave

import numpy as np
import pytest

from transcriber import Transcriber

SENTENCE = "The quick brown fox jumps over the lazy dog."


def _tts_wav(path):
    ps = ("Add-Type -AssemblyName System.Speech;"
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          f"$s.SetOutputToWaveFile('{path}');"
          f"$s.Speak('{SENTENCE}');$s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=60)


def _load_16k(path):
    with wave.open(str(path), "rb") as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        assert sw == 2
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype("float32") / 32768
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        data = np.interp(np.arange(0, len(data), sr / 16000), np.arange(len(data)), data).astype("float32")
    return data


def test_real_transcription(tmp_path, capsys):
    wav = tmp_path / "fox.wav"
    _tts_wav(wav)
    audio = _load_16k(wav)
    tr = Transcriber()  # defaults: large-v3-turbo, cuda/float16, falls back to cpu
    t = time.perf_counter()
    text = tr.transcribe(audio)
    dt = time.perf_counter() - t
    with capsys.disabled():
        print(f"\n[e2e] device={tr.device} compute={tr.compute_type} "
              f"audio={len(audio)/16000:.1f}s transcribe={dt:.2f}s text={text!r}")
    norm = lambda s: re.findall(r"[a-z]+", s.lower())
    expected, got = norm(SENTENCE), set(norm(text))
    hits = sum(w in got for w in expected)
    assert hits >= len(expected) - 1, text
