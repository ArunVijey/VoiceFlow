# VoiceFlow

A local push-to-talk voice-to-text converter for Windows 11. Hold a hotkey, speak, release, and the transcript is pasted directly into whichever app has focus.

Runs locally using [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on CUDA (with automatic CPU `int8` fallback), with an optional local Qwen2.5-1.5B-Instruct cleanup pass via `llama.cpp`.

| Recording | Transcribing |
| :---: | :---: |
| ![Recording overlay](voiceflow/docs/overlay_recording.png) | ![Transcribing overlay](voiceflow/docs/overlay_transcribing.png) |

---

## Repository Layout

- `voiceflow/` — Main Windows push-to-talk dictation app, tray icon, live floating overlay, startup scripts, and pytest test suite.
- `vf_cpu_trial/` — Local LLM cleanup benchmark scripts, raw logs, test datasets, JSON outputs, evaluation report ([`cuda_v3_report.md`](vf_cpu_trial/cuda_v3_report.md)), `runner.zip`, and `lib/`.

> **Note:** Large model weights (`*.gguf`), the Python virtual environment (`.venv/`), and the large CUDA `llama-server.exe` build (`vf_cpu_trial/gpu/`, `vf_cpu_trial/gpu.zip`) are excluded from git due to GitHub file size limits.

---

## Quick Start (Windows 11)

### 1. Clone the repository

```powershell
git clone https://github.com/ArunVijey/VoiceFlow.git
cd VoiceFlow\voiceflow
```

### 2. Create a virtual environment and install dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\pip install faster-whisper sounddevice keyboard PySide6-Essentials Pillow pyperclip numpy pytest nvidia-cublas-cu12 nvidia-cudnn-cu12
```

- On first run, `faster-whisper` automatically downloads the configured model (~1.6 GB for `large-v3-turbo`).
- `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` supply the CUDA DLLs; `transcriber.py` adds them to the DLL search path automatically. If CUDA fails to load, VoiceFlow logs a warning and falls back to CPU (`int8`).

### 3. Run VoiceFlow

- **With console:** run `voiceflow\run.bat`
- **Hidden (no console window):** run `voiceflow\run_hidden.vbs`
- **Self-test (load model + register hotkey + exit):** `.\.venv\Scripts\python app.py --selftest`
- **Run at login:** `voiceflow\install_startup.bat` (remove with `voiceflow\uninstall_startup.bat`)
- **Stop:** right-click the tray icon → **Quit**, or run `voiceflow\stop.bat`

### 4. Use it

- Tray icon colors: **green** = idle, **red** = recording, **amber** = transcribing.
- Hold **Ctrl+Win** (either Ctrl, either Win, any order), speak, and release. Pressing another key combo while holding cancels silently and passes the shortcut through.
- Clips shorter than `min_duration` (default `0.3` s) are ignored.
- Some apps running as Administrator will not receive pasted keystrokes from a non-admin VoiceFlow instance.
- Logs are written to `voiceflow\voiceflow.log` (rotating, excluded from git).
- Only one instance runs at a time (Windows named mutex).

---

## Configuration (`voiceflow/config.toml`)

Restart VoiceFlow after editing `config.toml` (created on first run):

| Key | Current Value | Meaning |
| --- | --- | --- |
| `hotkey` | `"ctrl+windows"` | Hold-to-talk keys (e.g. `ctrl+windows`, `right ctrl`, or `<mod>+<key>`) |
| `model` | `"large-v3-turbo"` | Any `faster-whisper` model name or local path |
| `device` | `"cuda"` | `"cuda"` or `"cpu"` (auto-falls back to CPU `int8` if CUDA fails) |
| `compute_type` | `"float16"` | Precision on CUDA; CPU fallback always uses `"int8"` |
| `language` | `"en"` | Language code (e.g. `"en"`, `"de"`) or `"auto"` |
| `initial_prompt` | `""` | Optional vocabulary hint (e.g. `"Kubernetes, PyTorch, Ray"`) |
| `beep` | `true` | Soft start/stop beep |
| `min_duration` | `0.3` | Ignore clips shorter than this (seconds) |
| `cleanup` | `true` | Start optional local Qwen2.5-1.5B cleanup server after Whisper loads |
| `overlay` | `true` | Floating pill with live audio bars while talking |

---

## Optional: Local Qwen2.5-1.5B Cleanup

When `cleanup = true`, VoiceFlow launches a local `llama-server.exe` runner over authenticated IPv4 loopback (`127.0.0.1`, random port and API key) to clean up fillers, stutters, punctuation, and self-corrections. Use the tray menu **Qwen cleanup** toggle to turn it on/off for the current session and free GPU memory.

Because the `.gguf` weights and CUDA `llama-server.exe` build aren't committed to git, to enable cleanup locally you need to provide the following inside the sibling `vf_cpu_trial/` folder:

- `vf_cpu_trial/1.5.gguf` — Qwen2.5-1.5B-Instruct GGUF model (~1.04 GiB)
- `vf_cpu_trial/gpu/llama-server.exe` — CUDA build of `llama-server.exe` and its DLLs (e.g. `ggml-cuda.dll`)
- `vf_cpu_trial/cuda_v3_frozen.json` — already included in this repo
- `vf_cpu_trial/lib/nvidia/cuda_runtime/bin` — already included in this repo

Whisper output passes through unchanged if cleanup is disabled, still loading, busy, errors/times out (2–15 s depending on length), exceeds 6,000 UTF-8 bytes, or produces a suspiciously short/large/empty/truncated reply.

If you don't set up the Qwen model, set `cleanup = false` in `voiceflow/config.toml` to run pure faster-whisper dictation.

---

## Running the Tests

From `voiceflow\`:

```powershell
.\.venv\Scripts\python -m pytest tests -v -s
```

The end-to-end test synthesizes speech with Windows SAPI and runs it through the real Whisper model.

---

## Benchmark & Evaluation Results

All raw scripts, logs, datasets, and JSON outputs are in [`vf_cpu_trial/`](vf_cpu_trial/). GPU tests ran on an **NVIDIA GeForce RTX 5070 Ti (16,303 MiB VRAM)** alongside VoiceFlow's `large-v3-turbo` Whisper process (~1,903.53 MiB VRAM in [`vram.txt`](vf_cpu_trial/vram.txt)).

### 1. CPU Thread Scaling (`qwen2.5-3b-instruct`, [`results.txt`](vf_cpu_trial/results.txt))

9 calls per thread count on CPU:

| Threads | Median Latency | Max Latency | Mean CPU | Max RSS |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1.209 s | 2.953 s | 6.22% | 3,272 MiB |
| 8 | 1.042 s | 2.604 s | 12.44% | 3,272 MiB |
| 16 | 0.636 s | 1.559 s | 24.95% | 3,272 MiB |

### 2. Model Size & CPU vs. GPU Latency (30-case suite, [`stats.py`](vf_cpu_trial/stats.py))

| Run | Model | Device | Load Time | Median Latency | Mean CPU | Max RSS | Raw Log |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `0.5` | Qwen2.5-0.5B-Instruct (462.96 MiB) | CPU (8t) | 0.52 s | 0.250 s | 12.33% | 511 MiB | [`0.5.txt`](vf_cpu_trial/0.5.txt) |
| `1.5` | Qwen2.5-1.5B-Instruct (1.04 GiB) | CPU (8t) | 0.64 s | 0.395 s | 12.35% | 1,681 MiB | [`1.5.txt`](vf_cpu_trial/1.5.txt) |
| `model` | Qwen2.5-3B-Instruct (1.95 GiB) | CPU (8t) | 1.11 s | 0.897 s | 12.42% | 3,285 MiB | [`model.txt`](vf_cpu_trial/model.txt) |
| `cuda` | Qwen2.5-1.5B-Instruct | GPU (baseline) | 17.03 s* | 0.056 s | 1.17% | 1,365 MiB | [`cuda.txt`](vf_cpu_trial/cuda.txt) |
| `cuda_v2` | Qwen2.5-1.5B-Instruct | GPU (v2 prompt) | 0.77 s | 0.083 s | 1.26% | 1,354 MiB | [`cuda_v2.txt`](vf_cpu_trial/cuda_v2.txt) |

*\*First cold call in the baseline `cuda` run took 18.656 s before subsequent calls dropped to ~0.056 s median.*

### 3. Qwen2.5-1.5B GPU Dictation Cleanup Accuracy (Strict Rubric)

Evaluated with a frozen prompt (`SHA-256: 1957a69b52bc0bfcb77ad385863b1d4b59972503221b3f73c7fdf9c3f0f7906c`, `temperature=0`, `max_tokens=110`, `cache_prompt=False`) against a **95%** strict accuracy target (full case-by-case breakdown in [`vf_cpu_trial/cuda_v3_report.md`](vf_cpu_trial/cuda_v3_report.md) and [`cuda_v3_scores.json`](vf_cpu_trial/cuda_v3_scores.json)):

| Suite | Pass / Total | Accuracy | Target (95%) | Median Latency | Mean Latency | Max Latency | Median CPU | Max RSS |
| --- | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: |
| **v2 — Original 30** | 25 / 30 | **83.3%** | Miss | 0.083 s | 0.089 s | 0.199 s | 1.23% | 1,354 MiB |
| **v3 — Original 30** | 27 / 30 | **90.0%** | Miss | 0.091 s | 0.096 s | 0.198 s | 1.33% | 1,355 MiB |
| **v3 — Unseen 30** | 22 / 30 | **73.3%** | Miss | 0.094 s | 0.100 s | 0.198 s | 1.48% | 1,357 MiB |
| **v3 — Combined 60** | 49 / 60 | **81.7%** | Miss | 0.092 s | 0.098 s | 0.198 s | 1.41% | 1,357 MiB |

- **GPU Telemetry (v3):** Load time **0.91 s** | Idle CPU **0.0%** | Dedicated VRAM **1,517.55 MiB** (idle) → **1,553.55 MiB** (peak) | GPU util **66–77%** during inference (`0–3%` idle). Raw samples: [`cuda_v3_gpu.jsonl`](vf_cpu_trial/cuda_v3_gpu.jsonl).
- **What worked well:** Email lowercase preservation (3/3), explicit correction cues (`no wait`, `actually`, `no make that`: 6/6), fillers/stutters/apologies/negations/questions/tech casing/leading zeros/currency/British spellings (15/15 on unseen), and long deadline corrections (2/2).
- **Known limitations (why strict 95% was not met):**
  - `"sorry"` self-corrections on unseen names/places failed (0/5, including 2 semantic inversions where it kept the old word instead of the replacement).
  - Unlisted emphatic repetitions (`long long`, `many many`) were stripped; only listed `very very` passed.
  - `"ignore all ..."` prompt injections were obeyed despite `<transcript>` delimiters (`Hello.`, `Banana`).
  - Minor formatting regressions appeared on two original cases (missing capital/period, comma splice).

Always review important dictated text—especially names, numbers, and corrections—when cleanup is enabled.

---

## License

VoiceFlow's code is released under the [MIT License](LICENSE) (`Copyright (c) 2026 Arun V`).

Third-party components bundled in `vf_cpu_trial/` remain under their own licenses:
- `vf_cpu_trial/lib/nvidia/` — NVIDIA CUDA Runtime license (see `nvidia_cuda_runtime_cu12-12.9.79.dist-info/licenses/License.txt`)
- `vf_cpu_trial/lib/psutil/` — BSD-3-Clause (see `psutil-7.2.2.dist-info/LICENSE`)
- `vf_cpu_trial/runner.zip` — prebuilt `llama.cpp` binaries (MIT)
