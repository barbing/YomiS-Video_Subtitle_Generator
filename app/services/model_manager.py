from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Signal, Slot

from app.config import LOCAL_WHISPER_DIR

WHISPER_REPO_ID = "openai/whisper-large-v3"
WHISPER_MODEL_FILES = (
    "added_tokens.json",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "normalizer.json",
    "preprocessor_config.json",
    "special_tokens_map.json",
    "tokenizer_config.json",
    "tokenizer.json",
    "vocab.json",
)
WHISPER_FILE_URLS = {
    name: f"https://huggingface.co/{WHISPER_REPO_ID}/resolve/main/{name}?download=true"
    for name in WHISPER_MODEL_FILES
}
REQUIRED_WHISPER_FILES = (
    "config.json",
    "generation_config.json",
    "model.safetensors",
    "preprocessor_config.json",
    "tokenizer.json",
)


class WhisperModelManager:
    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = model_dir or LOCAL_WHISPER_DIR

    def missing_files(self) -> list[str]:
        return [name for name in WHISPER_MODEL_FILES if not (self.model_dir / name).exists()]

    def missing_required_files(self) -> list[str]:
        return [name for name in REQUIRED_WHISPER_FILES if not (self.model_dir / name).exists()]

    def is_complete(self) -> bool:
        return not self.missing_files()

    def status_text(self) -> str:
        missing = self.missing_files()
        if not missing:
            return f"Local Whisper snapshot is ready at `{self.model_dir.as_posix()}`."
        if len(missing) == len(WHISPER_MODEL_FILES):
            return "Local Whisper snapshot is missing. Download it for offline/local use."
        if len(missing) <= 3:
            return f"Local Whisper snapshot is incomplete. Missing: {', '.join(missing)}"
        return f"Local Whisper snapshot is incomplete. Missing {len(missing)} files."

    def download(
        self,
        progress_callback: Callable[[int], None] | None = None,
        status_callback: Callable[[str], None] | None = None,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> None:
        self.model_dir.mkdir(parents=True, exist_ok=True)
        total_files = len(WHISPER_MODEL_FILES)

        for index, filename in enumerate(WHISPER_MODEL_FILES, start=1):
            if cancel_requested and cancel_requested():
                raise RuntimeError("Download cancelled.")
            if status_callback:
                status_callback(f"Downloading Whisper file {index}/{total_files}: {filename}")
            self._download_file(
                filename=filename,
                url=WHISPER_FILE_URLS[filename],
                cancel_requested=cancel_requested,
            )
            if progress_callback:
                progress_callback(int((index / total_files) * 100))

    def _download_file(
        self,
        filename: str,
        url: str,
        cancel_requested: Callable[[], bool] | None = None,
    ) -> None:
        target_path = self.model_dir / filename
        temp_path = target_path.with_suffix(target_path.suffix + ".part")
        request = Request(url, headers={"User-Agent": "YomiSub-Studio/0.1"})

        try:
            with urlopen(request, timeout=120) as response, temp_path.open("wb") as output_file:
                while True:
                    if cancel_requested and cancel_requested():
                        raise RuntimeError("Download cancelled.")
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    output_file.write(chunk)
        except RuntimeError:
            if temp_path.exists():
                temp_path.unlink()
            raise
        except URLError as exc:
            if temp_path.exists():
                temp_path.unlink()
            raise RuntimeError(f"Failed to download {filename}: {exc.reason}") from exc
        except Exception:
            if temp_path.exists():
                temp_path.unlink()
            raise

        temp_path.replace(target_path)


class WhisperDownloadWorker(QObject):
    progress_changed = Signal(int)
    status_changed = Signal(str)
    finished = Signal(bool, str)

    def __init__(self, manager: WhisperModelManager | None = None) -> None:
        super().__init__()
        self.manager = manager or WhisperModelManager()
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    @Slot()
    def run(self) -> None:
        try:
            self.manager.download(
                progress_callback=self.progress_changed.emit,
                status_callback=self.status_changed.emit,
                cancel_requested=lambda: self._cancel_requested,
            )
            self.finished.emit(True, "Local Whisper snapshot is ready.")
        except Exception as exc:
            self.finished.emit(False, str(exc))
