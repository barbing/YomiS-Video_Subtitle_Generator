from __future__ import annotations

import subprocess
import time
import uuid
from pathlib import Path
from threading import Event

from app.config import FFMPEG_BINARY


class AudioExtractor:
    def __init__(self, ffmpeg_binary: str = FFMPEG_BINARY) -> None:
        self.ffmpeg_binary = ffmpeg_binary
        self._process: subprocess.Popen[str] | None = None

    def extract(self, source_path: Path, temp_dir: Path, cancel_event: Event | None = None) -> Path:
        temp_dir.mkdir(parents=True, exist_ok=True)
        audio_path = temp_dir / f"{source_path.stem}_{uuid.uuid4().hex[:8]}.wav"
        command = [
            self.ffmpeg_binary,
            "-y",
            "-i",
            str(source_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(audio_path),
        ]

        try:
            self._process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"ffmpeg was not found. Install ffmpeg or set YOMISUB_FFMPEG_BIN. Attempted: {self.ffmpeg_binary}"
            ) from exc

        while self._process.poll() is None:
            if cancel_event and cancel_event.is_set():
                self.cancel()
                raise RuntimeError("Audio extraction cancelled.")
            time.sleep(0.1)

        process = self._process
        stdout, stderr = process.communicate()
        return_code = process.returncode
        self._process = None

        if return_code != 0:
            error_message = stderr.strip() or stdout.strip() or "Unknown ffmpeg error."
            raise RuntimeError(f"ffmpeg failed for {source_path.name}: {error_message}")
        if not audio_path.exists():
            raise RuntimeError(f"ffmpeg did not create an audio file for {source_path.name}.")

        return audio_path

    def cancel(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
