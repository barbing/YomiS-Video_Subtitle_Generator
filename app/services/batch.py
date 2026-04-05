from __future__ import annotations

import copy
import tempfile
from collections.abc import Callable
from pathlib import Path
from threading import Event

from app.models import AppSettings, BatchSummary, JobStatus, MediaJob
from app.services.audio import AudioExtractor
from app.services.discovery import MediaDiscovery
from app.services.srt import SrtWriter
from app.services.subtitle_format import SubtitleFormatter
from app.services.transcription import WhisperTranscriber


class BatchRunner:
    def __init__(
        self,
        discovery: MediaDiscovery | None = None,
        extractor: AudioExtractor | None = None,
        transcriber: WhisperTranscriber | None = None,
        srt_writer: SrtWriter | None = None,
        formatter: SubtitleFormatter | None = None,
    ) -> None:
        self.discovery = discovery or MediaDiscovery()
        self.extractor = extractor or AudioExtractor()
        self.transcriber = transcriber or WhisperTranscriber()
        self.srt_writer = srt_writer or SrtWriter()
        self.formatter = formatter or SubtitleFormatter()
        self.cancel_event = Event()

    def cancel(self) -> None:
        self.cancel_event.set()
        self.extractor.cancel()

    @staticmethod
    def _emit_job(callback: Callable[[MediaJob], None] | None, job: MediaJob) -> None:
        if callback:
            callback(copy.deepcopy(job))

    def run(
        self,
        settings: AppSettings,
        on_log: Callable[[str], None] | None = None,
        on_batch_started: Callable[[int], None] | None = None,
        on_job_created: Callable[[MediaJob], None] | None = None,
        on_job_updated: Callable[[MediaJob], None] | None = None,
        on_progress: Callable[[int, int], None] | None = None,
        on_preview_ready: Callable[[MediaJob], None] | None = None,
    ) -> BatchSummary:
        settings.output_dir.mkdir(parents=True, exist_ok=True)
        media_files = self.discovery.discover(settings.input_dir)
        if not media_files:
            raise RuntimeError("No supported video files were found in the selected input path.")

        output_map = self.discovery.build_output_map(media_files, settings.output_dir)
        jobs = [MediaJob(source_path=path, output_path=output_map[path]) for path in media_files]
        summary = BatchSummary(total_jobs=len(jobs))

        if on_batch_started:
            on_batch_started(len(jobs))
        for job in jobs:
            self._emit_job(on_job_created, job)

        finished_count = 0
        with tempfile.TemporaryDirectory(prefix="yomisub_") as temp_root:
            temp_dir = Path(temp_root)
            for index, job in enumerate(jobs):
                if self.cancel_event.is_set():
                    for remaining_job in jobs[index:]:
                        remaining_job.status = JobStatus.CANCELLED
                        summary.cancelled_jobs += 1
                        finished_count += 1
                        self._emit_job(on_job_updated, remaining_job)
                        if on_progress:
                            on_progress(finished_count, len(jobs))
                    break

                try:
                    job.status = JobStatus.RUNNING
                    job.progress = 0.05
                    self._emit_job(on_job_updated, job)
                    if on_log:
                        on_log(f"Extracting audio: {job.source_path.name}")
                    job.temp_audio_path = self.extractor.extract(job.source_path, temp_dir, self.cancel_event)
                    job.progress = 0.20
                    self._emit_job(on_job_updated, job)

                    if on_log:
                        on_log(f"Transcribing: {job.source_path.name}")
                    detected_language, segments = self.transcriber.transcribe(
                        job.temp_audio_path,
                        settings,
                        progress_callback=lambda value, current_job=job: self._update_job_progress(
                            current_job, 0.20 + (value * 0.55), on_job_updated
                        ),
                        cancel_event=self.cancel_event,
                    )
                    job.detected_language = detected_language
                    job.segment_list = self.formatter.format(segments)
                    job.progress = 0.95
                    self._emit_job(on_job_updated, job)
                    self.srt_writer.write(job.output_path, job.segment_list)
                    job.progress = 1.0
                    job.status = JobStatus.COMPLETED
                    self._emit_job(on_job_updated, job)
                    if on_preview_ready:
                        on_preview_ready(copy.deepcopy(job))
                    summary.completed_jobs += 1
                    if on_log:
                        on_log(f"Saved subtitles: {job.output_path.name}")
                except Exception as exc:
                    if self.cancel_event.is_set():
                        job.status = JobStatus.CANCELLED
                        summary.cancelled_jobs += 1
                        if on_log:
                            on_log(f"Cancelled: {job.source_path.name}")
                    else:
                        job.status = JobStatus.FAILED
                        job.error = str(exc)
                        summary.failed_jobs += 1
                        if on_log:
                            on_log(f"Failed: {job.source_path.name} - {exc}")
                    self._emit_job(on_job_updated, job)

                finished_count += 1
                if on_progress:
                    on_progress(finished_count, len(jobs))

        return summary

    @staticmethod
    def _update_job_progress(
        job: MediaJob,
        progress_value: float,
        callback: Callable[[MediaJob], None] | None,
    ) -> None:
        job.progress = max(0.0, min(progress_value, 0.99))
        if callback:
            callback(copy.deepcopy(job))
