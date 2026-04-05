from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class SourceLanguageMode(str, Enum):
    AUTO = "auto"
    MANUAL = "manual"


class JobStatus(str, Enum):
    PENDING = "Pending"
    RUNNING = "Running"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"


@dataclass(slots=True)
class SubtitleSegment:
    index: int
    start_sec: float
    end_sec: float
    source_text: str
    translated_text: str = ""
    final_text: str = ""

    def __post_init__(self) -> None:
        if not self.final_text:
            self.final_text = self.translated_text or self.source_text


@dataclass(slots=True)
class AppSettings:
    input_dir: Path
    output_dir: Path
    source_language_mode: SourceLanguageMode = SourceLanguageMode.AUTO
    source_language_override: str | None = None
    target_language: str | None = None
    model_id: str = "openai/whisper-large-v3"
    device_mode: str = "auto"

    @property
    def translation_enabled(self) -> bool:
        return bool(self.target_language)

    @property
    def source_language(self) -> str | None:
        if self.source_language_mode == SourceLanguageMode.MANUAL:
            return self.source_language_override
        return None


@dataclass(slots=True)
class MediaJob:
    source_path: Path
    output_path: Path
    temp_audio_path: Path | None = None
    detected_language: str | None = None
    status: JobStatus = JobStatus.PENDING
    error: str = ""
    progress: float = 0.0
    segment_list: list[SubtitleSegment] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        return self.source_path.name


@dataclass(slots=True)
class BatchSummary:
    total_jobs: int
    completed_jobs: int = 0
    failed_jobs: int = 0
    cancelled_jobs: int = 0
