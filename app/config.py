from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "YomiSub Studio"
APP_VERSION = "0.1.0"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCAL_WHISPER_DIR = PROJECT_ROOT / "models" / "whisper"
DEFAULT_WHISPER_MODEL_ID = os.getenv(
    "YOMISUB_WHISPER_MODEL",
    "models/whisper" if LOCAL_WHISPER_DIR.exists() else "openai/whisper-large-v3",
)
DEFAULT_DEVICE_MODE = "auto"

FFMPEG_BINARY = os.getenv("YOMISUB_FFMPEG_BIN", "ffmpeg")
MODEL_CACHE_DIR = Path(os.getenv("YOMISUB_MODEL_CACHE", Path.home() / ".cache" / "yomisub"))
