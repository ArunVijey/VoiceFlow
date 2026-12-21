# VoiceFlow

Tiny push-to-talk dictation for Windows 11. Hold a key, speak, release: the transcript is pasted into whatever app has focus. Runs locally with faster-whisper.

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\pip install faster-whisper sounddevice keyboard PySide6-Essentials Pillow pyperclip numpy pytest nvidia-cublas-cu12 nvidia-cudnn-cu12
```
The first run downloads the model (about 1.6 GB for `large-v3-turbo`). The cuBLAS/cuDNN pip packages supply the CUDA DLLs; `transcriber.py` adds them to the DLL search path automatically. If CUDA fails to load, the app logs a warning and falls back to CPU (`int8`).

## Use
- `run.bat` starts it (console visible). `run_hidden.vbs` starts it with no window.
- A tray icon appears: green = idle, red = recording, amber = transcribing.
- Hold **Ctrl+Win** (either Ctrl, either Win, any order), speak, release. Using another shortcut with them (e.g. Ctrl+Win+Left) cancels silently and passes through. Clips under 0.3 s are ignored.
- Tray menu: **Open config**, **Quit**.
- `python app.py --selftest` loads the model, registers the hotkey and exits.
- Logs: `voiceflow.log` (rotating). Some apps running as admin will not receive keystrokes from a non-admin VoiceFlow.

## Config (`config.toml`, created on first run; restart after editing)
| key | default | meaning |
|---|---|---|
| hotkey | `ctrl+windows` | keys to hold: `ctrl+windows`, a single key such as `right ctrl`, or `<mod>+<key>` (names the `keyboard` library accepts) |
| model | `large-v3-turbo` | faster-whisper model name or path |
| device | `cuda` | `cuda` or `cpu` |
| compute_type | `float16` | CPU fallback uses `int8` |
| language | `auto` | `auto` or a code like `en` |
| initial_prompt | `""` | vocabulary hint |
| beep | `true` | soft beep on start/stop |
| min_duration | `0.3` | seconds |

## Run all the time / Stop it
- `run_hidden.vbs` launches the app with the venv's `pythonw.exe`, no console window, from any location. Output goes to `voiceflow.log`.
- Only one copy runs at a time (named Windows mutex); a second launch logs "Another VoiceFlow instance is already running" and exits.
- `install_startup.bat` creates `VoiceFlow.lnk` in your Startup folder so it starts at login. `uninstall_startup.bat` removes it.
- Stop it: tray menu **Quit**, or run `stop.bat`. The app writes `voiceflow.pid`; `stop.bat` checks that PID is really this app's python/pythonw before killing it (stale PID files are cleaned up, no other pythonw is touched) and reports whether anything was running.

## Local text cleanup
`cleanup = true` in config.toml starts Qwen2.5 1.5B in the background after Whisper loads.
Use **Qwen cleanup** in the tray for this session. Off stops the server and frees its GPU memory.
Toggle off and on to retry a failed load. Edit config.toml to change the next launch.

Keep the sibling `../vf_cpu_trial/` directory with `1.5.gguf`, `cuda_v3_frozen.json`,
`gpu/llama-server.exe` and its DLLs, and `lib/nvidia/cuda_runtime/bin`. Uses the existing
VoiceFlow venv cuBLAS DLLs, 64-bit Windows and NVIDIA driver. No benchmark scripts run.
The hidden offline runner uses authenticated IPv4 loopback and a random port and key.
Quit and stop.bat release the runner through a Windows job.

Whisper text passes through unchanged during loading, when busy, on errors or timeout
(2 to 15 seconds depending on length), for inputs above 6,000 UTF-8 bytes, and for
empty, length-limited or suspiciously short or large replies. The 8,192-token context
allows up to 3,000 generated tokens. Review important text, especially names, numbers
and corrections. A normal completion can still omit words or change meaning.

## Tests
`.\.venv\Scripts\python -m pytest tests -v -s` (the end-to-end test synthesizes speech with Windows SAPI and runs the real model).
