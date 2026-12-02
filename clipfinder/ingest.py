"""Load a transcript from a JSON file, a YouTube URL, or a local media file."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from clipfinder.errors import ClipfinderError
from clipfinder.local_whisper import transcribe_media
from clipfinder.text import TRANSCRIPT_SOURCES, make_transcript, segment_from_text
from clipfinder.types import Segment, Transcript, Word
from clipfinder.youtube import language_list, load_youtube, parse_video_id

SAMPLE_TRANSCRIPT = Path(__file__).resolve().parent / "fixtures" / "sample_transcript.json"

VIDEO_EXTENSIONS = {".mp4", ".mkv", ".webm", ".mov", ".m4v"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}
MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS


class _WordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    start: float
    end: float


class _SegmentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    start: float
    end: float
    words: list[_WordIn] | None = None


class _TranscriptFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = "Untitled"
    language: str | None = None
    transcript_source: str = "fixture"
    video_id: str | None = None
    segments: list[_SegmentIn]


def load_input(value: str, *, language: str, whisper_model: str) -> Transcript:
    path = Path(value)
    if path.is_file():
        suffix = path.suffix.lower()
        if suffix == ".json":
            return load_transcript_file(path)
        if suffix in MEDIA_EXTENSIONS:
            return transcribe_media(path, language=language, model_size=whisper_model)
        raise ClipfinderError(f"Unsupported file type '{suffix or path.name}'.")
    if path.exists() and path.is_dir():
        raise ClipfinderError(f"Expected a file or YouTube URL, got a directory: {value}")
    if _looks_like_youtube(value):
        return load_youtube(value, language_list(language))
    raise ClipfinderError(f"File not found: {value}")


def load_transcript_file(path: Path) -> Transcript:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        parsed = _TranscriptFile.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise ClipfinderError(f"Could not read transcript JSON {path.name}: {_first_line(exc)}") from exc
    source = parsed.transcript_source if parsed.transcript_source in TRANSCRIPT_SOURCES else "transcript_file"
    segments = [_to_segment(item) for item in parsed.segments]
    return make_transcript(
        title=parsed.title,
        transcript_source=source,
        language=parsed.language,
        segments=segments,
        video_id=parsed.video_id,
        caption_backend=None,
    )


def media_path_for(value: str) -> str | None:
    path = Path(value)
    if path.is_file() and path.suffix.lower() in MEDIA_EXTENSIONS:
        return str(path)
    return None


def _to_segment(item: _SegmentIn) -> Segment:
    if item.words:
        words = tuple(
            Word(text=word.text.strip(), start=float(word.start), end=float(word.end))
            for word in item.words
            if word.text.strip()
        )
        text = " ".join(word.text for word in words) if words else item.text
        end = float(item.end)
        start = float(item.start)
        if words:
            end = max(end, words[-1].end)
        return Segment(text=text.strip(), start=start, end=end, words=words)
    return segment_from_text(item.text, float(item.start), float(item.end))


def _looks_like_youtube(value: str) -> bool:
    stripped = value.strip()
    if "://" in stripped or "youtu.be" in stripped or "youtube.com" in stripped:
        return True
    try:
        parse_video_id(stripped)
    except ClipfinderError:
        return False
    return True


def _first_line(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    return text[:300] if text else exc.__class__.__name__
