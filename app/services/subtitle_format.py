from __future__ import annotations

import math
import re

from app.models import SubtitleSegment

MAX_CUE_DURATION_SEC = 5.5
MAX_CHARS_PER_LINE = 42
MAX_LINES_PER_CUE = 2
MAX_CHARS_PER_CUE = MAX_CHARS_PER_LINE * MAX_LINES_PER_CUE
MIN_CUE_DURATION_SEC = 1.4
MAX_MERGED_CUE_DURATION_SEC = 6.2
SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?。！？])\s+")


class SubtitleFormatter:
    def format(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        formatted: list[SubtitleSegment] = []
        next_index = 1
        for segment in segments:
            formatted.extend(self._split_segment(segment, next_index))
            next_index = len(formatted) + 1
        return self._merge_short_cues(formatted)

    def _split_segment(self, segment: SubtitleSegment, start_index: int) -> list[SubtitleSegment]:
        text = self._clean_text(segment.final_text or segment.source_text)
        if not text:
            return []

        duration = max(segment.end_sec - segment.start_sec, 0.0)
        chunk_count = self._target_chunk_count(text, duration)
        chunks = self._partition_text(text, chunk_count)
        if not chunks:
            chunks = [text]

        weights = [max(len(chunk.replace("\n", "").replace(" ", "")), 1) for chunk in chunks]
        total_weight = sum(weights)
        start_sec = segment.start_sec
        formatted: list[SubtitleSegment] = []

        for offset, chunk in enumerate(chunks):
            if offset == len(chunks) - 1:
                end_sec = max(start_sec, segment.end_sec)
            else:
                end_sec = start_sec + (duration * (weights[offset] / total_weight))

            final_text = self._wrap_text(chunk)
            source_text = self._derive_field_text(segment.source_text, segment.final_text, chunk)
            translated_text = self._derive_field_text(segment.translated_text, segment.final_text, chunk)

            formatted.append(
                SubtitleSegment(
                    index=start_index + offset,
                    start_sec=start_sec,
                    end_sec=end_sec,
                    source_text=source_text,
                    translated_text=translated_text,
                    final_text=final_text,
                )
            )
            start_sec = end_sec

        return formatted

    def _merge_short_cues(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        if not segments:
            return []

        merged = [segments[0]]
        for segment in segments[1:]:
            previous = merged[-1]
            combined_duration = segment.end_sec - previous.start_sec
            gap = abs(segment.start_sec - previous.end_sec)
            combined_text = self._clean_text(f"{previous.final_text} {segment.final_text}")
            is_short = (segment.end_sec - segment.start_sec) < MIN_CUE_DURATION_SEC

            if (
                is_short
                and gap <= 0.01
                and combined_duration <= MAX_MERGED_CUE_DURATION_SEC
                and len(combined_text) <= MAX_CHARS_PER_CUE + 10
            ):
                merged[-1] = SubtitleSegment(
                    index=previous.index,
                    start_sec=previous.start_sec,
                    end_sec=segment.end_sec,
                    source_text=self._join_field(previous.source_text, segment.source_text),
                    translated_text=self._join_field(previous.translated_text, segment.translated_text),
                    final_text=self._wrap_text(combined_text),
                )
                continue

            merged.append(segment)

        for index, segment in enumerate(merged, start=1):
            segment.index = index
        return merged

    @staticmethod
    def _clean_text(text: str) -> str:
        return re.sub(r"\s+", " ", text).strip()

    def _target_chunk_count(self, text: str, duration: float) -> int:
        duration_chunks = max(1, math.ceil(duration / MAX_CUE_DURATION_SEC))
        text_chunks = max(1, math.ceil(len(text) / MAX_CHARS_PER_CUE))
        return max(duration_chunks, text_chunks)

    def _partition_text(self, text: str, chunk_count: int) -> list[str]:
        sentences = [part.strip() for part in SENTENCE_BREAK_RE.split(text) if part.strip()]
        if len(sentences) >= chunk_count:
            return self._partition_units(sentences, chunk_count)

        words = text.split()
        if not words:
            return []
        if len(words) <= chunk_count:
            return words
        return self._partition_units(words, chunk_count)

    def _partition_units(self, units: list[str], chunk_count: int) -> list[str]:
        if chunk_count <= 1 or len(units) <= 1:
            return [self._clean_text(" ".join(units))]

        total_chars = sum(len(unit) for unit in units)
        target_chars = max(total_chars / chunk_count, 1)
        chunks: list[str] = []
        current_units: list[str] = []
        current_chars = 0
        remaining_chunks = chunk_count

        for index, unit in enumerate(units):
            remaining_units = len(units) - index
            force_split = remaining_units == remaining_chunks
            proposed_chars = current_chars + len(unit)

            if current_units and (proposed_chars > target_chars * 1.2 or force_split):
                chunks.append(self._clean_text(" ".join(current_units)))
                current_units = [unit]
                current_chars = len(unit)
                remaining_chunks -= 1
                continue

            current_units.append(unit)
            current_chars = proposed_chars

        if current_units:
            chunks.append(self._clean_text(" ".join(current_units)))

        normalized = [chunk for chunk in chunks if chunk]
        if len(normalized) > chunk_count:
            merged_tail = " ".join(normalized[chunk_count - 1 :])
            normalized = normalized[: chunk_count - 1] + [self._clean_text(merged_tail)]
        return normalized

    def _wrap_text(self, text: str) -> str:
        words = text.split()
        if not words:
            return ""

        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if len(candidate) <= MAX_CHARS_PER_LINE:
                current = candidate
                continue
            lines.append(current)
            current = word

        lines.append(current)
        if len(lines) <= MAX_LINES_PER_CUE:
            return "\n".join(lines)

        total_chars = sum(len(word) for word in words)
        target_chars = total_chars / 2
        first_line_words: list[str] = []
        second_line_words: list[str] = []
        first_line_chars = 0

        for word in words:
            if not first_line_words:
                first_line_words.append(word)
                first_line_chars += len(word)
                continue

            projected = first_line_chars + len(word)
            if projected <= target_chars or not second_line_words:
                first_line_words.append(word)
                first_line_chars = projected
            else:
                second_line_words.append(word)

        if not second_line_words:
            midpoint = max(1, len(words) // 2)
            first_line_words = words[:midpoint]
            second_line_words = words[midpoint:]

        return "\n".join([" ".join(first_line_words), " ".join(second_line_words)]).strip()

    @staticmethod
    def _derive_field_text(original: str, final_text: str, chunk_text: str) -> str:
        if not original:
            return ""
        cleaned_original = re.sub(r"\s+", " ", original).strip()
        cleaned_final = re.sub(r"\s+", " ", final_text or "").strip()
        if cleaned_original == cleaned_final:
            return chunk_text
        return original

    def _join_field(self, left: str, right: str) -> str:
        joined = self._clean_text(f"{left} {right}".strip())
        return self._wrap_text(joined) if joined else ""
