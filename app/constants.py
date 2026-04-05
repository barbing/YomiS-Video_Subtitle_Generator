from __future__ import annotations

from typing import Final

LANGUAGE_OPTIONS: Final[list[tuple[str, str]]] = [
    ("ar", "Arabic"),
    ("bn", "Bengali"),
    ("bg", "Bulgarian"),
    ("zh", "Chinese"),
    ("cs", "Czech"),
    ("da", "Danish"),
    ("nl", "Dutch"),
    ("en", "English"),
    ("fi", "Finnish"),
    ("fr", "French"),
    ("de", "German"),
    ("el", "Greek"),
    ("he", "Hebrew"),
    ("hi", "Hindi"),
    ("hu", "Hungarian"),
    ("id", "Indonesian"),
    ("it", "Italian"),
    ("ja", "Japanese"),
    ("ko", "Korean"),
    ("ms", "Malay"),
    ("no", "Norwegian"),
    ("fa", "Persian"),
    ("pl", "Polish"),
    ("pt", "Portuguese"),
    ("ro", "Romanian"),
    ("ru", "Russian"),
    ("es", "Spanish"),
    ("sv", "Swedish"),
    ("th", "Thai"),
    ("tr", "Turkish"),
    ("uk", "Ukrainian"),
    ("ur", "Urdu"),
    ("vi", "Vietnamese"),
]

WHISPER_MODEL_OPTIONS: Final[list[tuple[str, str]]] = [
    ("Local models/whisper", "models/whisper"),
    ("Hugging Face openai/whisper-large-v3", "openai/whisper-large-v3"),
]
DEVICE_OPTIONS: Final[list[tuple[str, str]]] = [
    ("auto", "Auto"),
    ("cpu", "CPU"),
    ("cuda", "CUDA"),
]

VIDEO_EXTENSIONS: Final[set[str]] = {
    ".3gp",
    ".avi",
    ".flv",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".ts",
    ".webm",
    ".wmv",
}


def language_name(code: str | None) -> str:
    if not code:
        return "Unknown"
    for item_code, item_name in LANGUAGE_OPTIONS:
        if item_code == code:
            return item_name
    return code


def language_code_from_name(name: str | None) -> str | None:
    if not name:
        return None
    lowered = name.strip().lower()
    for item_code, item_name in LANGUAGE_OPTIONS:
        if item_name.lower() == lowered:
            return item_code
    return None
