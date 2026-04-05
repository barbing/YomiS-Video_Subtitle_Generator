# YomiSub Studio

Windows-first desktop app for batch video subtitle generation with Hugging Face `transformers` + `openai/whisper-large-v3`, with local transcription or local English translation, and `.srt` export.

## Features

- Browse either a single input video file or an input folder from a `PySide6` desktop UI
- Discover supported video files and export flat `.srt` output
- Extract mono 16k audio with `ffmpeg`
- Run local `openai/whisper-large-v3` transcription through `transformers`
- Optionally use Whisper's built-in `translate` task for English subtitle output
- Auto-detect source language or force a manual source language
- Offer a first-launch local Whisper pre-downloader / repair flow for `models/whisper`
- Preview generated subtitle segments in a read-only table
- Re-shape long Whisper segments into shorter subtitle cues with line wrapping
- Continue the batch when one file fails

## Requirements

- Windows 10/11
- Python 3.10
- PyTorch available in the active environment
- `ffmpeg` available on `PATH` or configured with `YOMISUB_FFMPEG_BIN`

## Install

```powershell
D:\anaconda3\envs\manga-llm\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
D:\anaconda3\envs\manga-llm\python.exe -m app.main
```

## Notes

- Output is always flat. If two videos share the same filename stem, later files become `name_2.srt`, `name_3.srt`, and so on.
- The default model selection prefers the local `models/whisper` snapshot when present.
- On startup, the app offers to download or repair the local `models/whisper` snapshot when files are missing.
- Whisper translation is local and English-only.
- Translation preserves subtitle timing and only replaces cue text.
- If `models/whisper` exists, the app uses that local snapshot by default.
- A local `models/whisper` snapshot must include at least `config.json`, `model.safetensors`, `tokenizer.json`, `preprocessor_config.json`, and `generation_config.json`.

## Pre-download Whisper

```powershell
$base = "https://huggingface.co/openai/whisper-large-v3/resolve/main"
$target = "D:\Audio Translator\models\whisper"
New-Item -ItemType Directory -Force -Path $target | Out-Null
$files = @(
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
  "vocab.json"
)
foreach ($name in $files) {
  Invoke-WebRequest -Uri "$base/$name?download=true" -OutFile (Join-Path $target $name)
}
```
