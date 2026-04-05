from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import Event
from wave import open as wave_open

import numpy as np

from app.config import MODEL_CACHE_DIR, PROJECT_ROOT
from app.constants import language_code_from_name
from app.models import AppSettings, SubtitleSegment
from app.services.model_manager import REQUIRED_WHISPER_FILES


class WhisperTranscriber:
    REQUIRED_LOCAL_MODEL_FILES = REQUIRED_WHISPER_FILES

    def __init__(self) -> None:
        self._model_cache: dict[tuple[str, str], object] = {}

    def _resolve_device(self, device_mode: str) -> str:
        if device_mode in {"cpu", "cuda"}:
            return device_mode

        try:
            import torch

            if torch.cuda.is_available():
                return "cuda"
        except Exception:
            pass

        return "cpu"

    @staticmethod
    def _load_waveform(audio_path: Path) -> tuple[np.ndarray, int]:
        with wave_open(str(audio_path), "rb") as wav_file:
            frame_rate = wav_file.getframerate()
            sample_width = wav_file.getsampwidth()
            channels = wav_file.getnchannels()
            frame_count = wav_file.getnframes()
            raw_data = wav_file.readframes(frame_count)

        if sample_width != 2:
            raise RuntimeError(f"Unsupported WAV sample width {sample_width * 8} bits for {audio_path.name}.")

        audio = np.frombuffer(raw_data, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        return audio, frame_rate

    @staticmethod
    def _resolve_model_source(model_id: str) -> tuple[str, bool]:
        candidate = Path(model_id)
        if not candidate.is_absolute():
            candidate = (PROJECT_ROOT / candidate).resolve()
        if candidate.exists():
            return str(candidate), True
        return model_id, False

    @classmethod
    def _validate_local_model_dir(cls, model_dir: Path) -> None:
        missing = [name for name in cls.REQUIRED_LOCAL_MODEL_FILES if not (model_dir / name).exists()]
        if missing:
            raise RuntimeError(
                f"Local Whisper model folder is incomplete: {model_dir}. Missing files: {', '.join(missing)}"
            )

    def _load_model(self, model_id: str, device_mode: str):
        cache_key = (model_id, device_mode)
        if cache_key in self._model_cache:
            return self._model_cache[cache_key]

        try:
            import torch
            from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline
        except ImportError as exc:
            raise RuntimeError(
                "transformers is not installed in the current environment. Install it from requirements.txt."
            ) from exc

        device = self._resolve_device(device_mode)
        torch_dtype = torch.float16 if device == "cuda" else torch.float32
        pipeline_device = 0 if device == "cuda" else -1
        model_source, is_local = self._resolve_model_source(model_id)
        if is_local:
            self._validate_local_model_dir(Path(model_source))
        model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_source,
            dtype=torch_dtype,
            low_cpu_mem_usage=True,
            use_safetensors=True,
            cache_dir=str(MODEL_CACHE_DIR),
            local_files_only=is_local,
        )
        model.to(device)
        processor = AutoProcessor.from_pretrained(
            model_source,
            cache_dir=str(MODEL_CACHE_DIR),
            local_files_only=is_local,
        )
        asr_pipeline = pipeline(
            "automatic-speech-recognition",
            model=model,
            tokenizer=processor.tokenizer,
            feature_extractor=processor.feature_extractor,
            dtype=torch_dtype,
            device=pipeline_device,
        )
        loaded = {
            "device": device,
            "model": model,
            "processor": processor,
            "pipeline": asr_pipeline,
        }
        self._model_cache[cache_key] = loaded
        return loaded

    @staticmethod
    def _invert_lang_map(lang_to_id: dict[str, int]) -> dict[int, str]:
        inverted: dict[int, str] = {}
        for token, token_id in lang_to_id.items():
            normalized = token.removeprefix("<|").removesuffix("|>")
            inverted[token_id] = normalized
        return inverted

    def _detect_language(self, runtime: dict[str, object], audio_array: np.ndarray, sampling_rate: int) -> str | None:
        import torch

        processor = runtime["processor"]
        model = runtime["model"]
        inputs = processor.feature_extractor(
            audio_array,
            sampling_rate=sampling_rate,
            return_tensors="pt",
        )
        model_dtype = getattr(model, "dtype", None)
        input_features = inputs.input_features.to(device=model.device, dtype=model_dtype or inputs.input_features.dtype)
        detected_ids = model.detect_language(input_features=input_features)
        lang_map = self._invert_lang_map(model.generation_config.lang_to_id)
        return lang_map.get(int(detected_ids[0].item()))

    def transcribe(
        self,
        audio_path: Path,
        settings: AppSettings,
        progress_callback: Callable[[float], None] | None = None,
        cancel_event: Event | None = None,
    ) -> tuple[str | None, list[SubtitleSegment]]:
        runtime = self._load_model(settings.model_id, settings.device_mode)
        asr_pipeline = runtime["pipeline"]

        audio_array, sampling_rate = self._load_waveform(audio_path)
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("Transcription cancelled.")

        detected_language: str | None = settings.source_language or self._detect_language(runtime, audio_array, sampling_rate)
        task = "translate" if settings.translation_enabled and settings.target_language == "en" and detected_language != "en" else "transcribe"
        generate_kwargs = {"task": task}
        if detected_language:
            generate_kwargs["language"] = detected_language

        def monitor_progress(progress_batch) -> None:
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("Transcription cancelled.")
            if progress_callback is None:
                return
            current = progress_batch[:, 0].max().item()
            total = max(progress_batch[:, 1].max().item(), 1)
            progress_callback(min(float(current) / float(total), 1.0))

        result = asr_pipeline(
            {"raw": audio_array, "sampling_rate": sampling_rate},
            return_timestamps=True,
            return_language=True,
            monitor_progress=monitor_progress,
            generate_kwargs=generate_kwargs,
        )
        if progress_callback:
            progress_callback(1.0)

        result_segments: list[SubtitleSegment] = []
        chunks = result.get("chunks") or []
        for index, chunk in enumerate(chunks, start=1):
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("Transcription cancelled.")

            text = str(chunk.get("text", "")).strip()
            if not text:
                continue
            timestamp = chunk.get("timestamp") or (0.0, 0.0)
            start_sec = float(timestamp[0] or 0.0)
            end_sec = float(timestamp[1] or start_sec)
            if end_sec < start_sec:
                end_sec = start_sec

            result_segments.append(
                SubtitleSegment(
                    index=index,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    source_text=text if task == "transcribe" else "",
                    translated_text=text if task == "translate" else "",
                    final_text=text,
                )
            )

        if not result_segments:
            fallback_text = str(result.get("text", "")).strip()
            if fallback_text:
                result_segments.append(
                    SubtitleSegment(
                        index=1,
                        start_sec=0.0,
                        end_sec=0.0,
                        source_text=fallback_text if task == "transcribe" else "",
                        translated_text=fallback_text if task == "translate" else "",
                        final_text=fallback_text,
                    )
                )
        if detected_language is None:
            detected_language = language_code_from_name(str((chunks[0] if chunks else {}).get("language")))
        return detected_language, result_segments
