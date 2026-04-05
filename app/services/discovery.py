from __future__ import annotations

from pathlib import Path

from app.constants import VIDEO_EXTENSIONS


class MediaDiscovery:
    def discover(self, input_path: Path) -> list[Path]:
        if not input_path.exists():
            raise FileNotFoundError(f"Input path does not exist: {input_path}")

        if input_path.is_file():
            if input_path.suffix.lower() not in VIDEO_EXTENSIONS:
                raise ValueError(f"Input file is not a supported video: {input_path}")
            media_files = [input_path]
        else:
            media_files = [
                path
                for path in input_path.rglob("*")
                if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
            ]
        media_files.sort(key=lambda path: path.as_posix().lower())
        return media_files

    def build_output_map(self, media_files: list[Path], output_dir: Path) -> dict[Path, Path]:
        output_map: dict[Path, Path] = {}
        counts: dict[str, int] = {}
        for media_path in media_files:
            stem = media_path.stem.strip() or "subtitle"
            count = counts.get(stem, 0) + 1
            counts[stem] = count
            suffix = "" if count == 1 else f"_{count}"
            output_map[media_path] = output_dir / f"{stem}{suffix}.srt"
        return output_map
