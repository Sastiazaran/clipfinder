"""Transcribe a local video or audio file with faster-whisper.

The dependency is optional (``pip install 'clipfinder[whisper]'``) so tests and
the caption path do not download a model. The first transcription also
downloads the chosen Whisper weights onto the machine.
"""

from pathlib import Path

from clipfinder.errors import ClipfinderError
from clipfinder.text import clean_text, make_transcript, segment_from_text
from clipfinder.types import Segment, Transcript, Word


def transcribe_media(path: Path, *, language: str, model_size: str) -> Transcript:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise ClipfinderError(
            "Local transcription needs the whisper extra: pip install 'clipfinder[whisper]'"
        ) from exc

    whisper_language = None if language.strip() in {"", "auto"} else language.strip()
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments_iter, info = model.transcribe(
        str(path),
        word_timestamps=True,
        language=whisper_language,
        vad_filter=True,
    )
    segments: list[Segment] = []
    for raw in segments_iter:
        words: list[Word] = []
        for word in getattr(raw, "words", None) or []:
            token = clean_text(getattr(word, "word", ""))
            if not token:
                continue
            words.append(Word(token, float(word.start), float(word.end)))
        text = clean_text(getattr(raw, "text", ""))
        if not text:
            continue
        start = float(raw.start)
        end = float(raw.end)
        if words:
            segments.append(Segment(text=text, start=start, end=end, words=tuple(words)))
        else:
            segments.append(segment_from_text(text, start, end))
    duration = getattr(info, "duration", None)
    detected = getattr(info, "language", None) or whisper_language
    return make_transcript(
        title=path.stem,
        transcript_source="whisper",
        language=str(detected) if detected else None,
        segments=segments,
        duration_hint=float(duration) if duration else None,
        caption_backend=f"faster-whisper:{model_size}",
    )
