"""Caption cleanup and word timing when a source has no word timestamps."""

import html
import re

from clipfinder.errors import ClipfinderError
from clipfinder.types import Segment, Transcript, Word

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

TRANSCRIPT_SOURCES = {"youtube_captions", "whisper", "fixture", "transcript_file"}


def clean_text(value: str) -> str:
    text = html.unescape(value or "")
    text = _TAG.sub("", text)
    text = text.replace("\n", " ")
    return _SPACE.sub(" ", text).strip()


def approximate_words(text: str, start: float, end: float) -> tuple[Word, ...]:
    """Spread tokens evenly across a caption that has no word timing.

    YouTube's manual captions are usually phrase-level. Even spacing is a
    stand-in so sentence splitting and pause detection still have timestamps.
    Whisper and json3 captions replace these with real word times.
    """
    tokens = clean_text(text).split()
    if not tokens:
        return ()
    if end < start:
        end = start
    span = end - start
    if span <= 0:
        span = 0.05 * len(tokens)
        end = start + span
    step = span / len(tokens)
    words: list[Word] = []
    for index, token in enumerate(tokens):
        word_start = start + index * step
        word_end = start + (index + 1) * step
        words.append(Word(token, word_start, word_end))
    return tuple(words)


def segment_from_text(text: str, start: float, end: float) -> Segment:
    cleaned = clean_text(text)
    if end < start:
        end = start
    words = approximate_words(cleaned, start, end)
    if words and end < words[-1].end:
        end = words[-1].end
    return Segment(text=cleaned, start=start, end=end, words=words)


def make_transcript(
    *,
    title: str,
    transcript_source: str,
    language: str | None,
    segments: list[Segment],
    video_id: str | None = None,
    duration_hint: float | None = None,
    caption_backend: str | None = None,
) -> Transcript:
    if transcript_source not in TRANSCRIPT_SOURCES:
        raise ClipfinderError(f"Unknown transcript source: {transcript_source}")
    prepared: list[Segment] = []
    for segment in segments:
        if segment.words or not segment.text.strip():
            current = segment
        else:
            current = segment_from_text(segment.text, segment.start, segment.end)
        if current.text:
            prepared.append(current)
    prepared.sort(key=lambda item: (item.start, item.end))
    if not prepared:
        raise ClipfinderError("Transcript has no words.")
    return Transcript(
        title=title.strip() or "Untitled",
        transcript_source=transcript_source,
        language=language,
        segments=tuple(prepared),
        video_id=video_id,
        duration_hint=duration_hint,
        caption_backend=caption_backend,
    )
