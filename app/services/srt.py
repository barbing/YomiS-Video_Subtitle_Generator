from __future__ import annotations

from pathlib import Path

from app.models import SubtitleSegment


def format_srt_timestamp(seconds: float) -> str:
    total_millis = max(int(round(seconds * 1000)), 0)
    millis = total_millis % 1000
    total_seconds = total_millis // 1000
    secs = total_seconds % 60
    total_minutes = total_seconds // 60
    minutes = total_minutes % 60
    hours = total_minutes // 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


class SrtWriter:
    def build_content(self, segments: list[SubtitleSegment]) -> str:
        blocks: list[str] = []
        for visible_index, segment in enumerate(segments, start=1):
            text = (segment.final_text or segment.source_text).strip()
            if not text:
                continue
            blocks.append(
                "\n".join(
                    [
                        str(visible_index),
                        f"{format_srt_timestamp(segment.start_sec)} --> {format_srt_timestamp(segment.end_sec)}",
                        text,
                    ]
                )
            )
        return "\n\n".join(blocks).strip() + "\n"

    def write(self, output_path: Path, segments: list[SubtitleSegment]) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(self.build_content(segments), encoding="utf-8")
