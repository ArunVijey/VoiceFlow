"""Config loading. config.toml lives next to the app and is created with defaults on first run."""
import tomllib
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.toml"
LOG_PATH = APP_DIR / "voiceflow.log"

DEFAULTS = {
    "cleanup": True,
    "hotkey": "ctrl+windows",
    "model": "large-v3-turbo",
    "device": "cuda",
    "compute_type": "float16",
    "language": "auto",          # "auto" or a code such as "en"
    "initial_prompt": "",        # vocabulary / style hint, e.g. names you often say
    "beep": True,
    "min_duration": 0.3,         # seconds; shorter clips are ignored
    "overlay": True,             # floating pill showing recording / transcribing state
}

DEFAULT_TOML = '''# VoiceFlow configuration
hotkey = "ctrl+windows"      # hold to talk (or a single key such as "right ctrl")
model = "large-v3-turbo"     # any faster-whisper model name or local path
device = "cuda"              # "cuda" or "cpu" (falls back to cpu automatically if CUDA fails)
compute_type = "float16"     # cpu fallback always uses "int8"
language = "auto"            # "auto" or e.g. "en", "de"
initial_prompt = ""          # vocabulary hint, e.g. "Kubernetes, PyTorch, Ray"
beep = true                  # soft beep at start/stop
min_duration = 0.3           # ignore clips shorter than this (seconds)
cleanup = true               # local Qwen cleanup at startup
overlay = true               # floating pill with live audio bars while you talk
'''


def load_config(path: Path = CONFIG_PATH) -> dict:
    """Load config, creating the file with defaults if missing. Unknown keys are kept."""
    path = Path(path)
    if not path.exists():
        path.write_text(DEFAULT_TOML, encoding="utf-8")
    with open(path, "rb") as f:
        user = tomllib.load(f)
    cfg = dict(DEFAULTS)
    cfg.update(user)
    return cfg

