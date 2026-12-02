"""Parse YouTube's json3 caption format into segments.

yt-dlp can save this format with word-ish offsets (``tOffsetMs``). Events that
are only a newline are skipped.
"""

import html

from clipfinder.errors import ClipfinderError
from clipfinder.text import clean_text
from clipfinder.types import Segment, Word


def parse_json3(payload: dict) -> list[Segment]:
    if not isinstance(payload, dict):
        raise ClipfinderError("Caption file is not a json3 object.")
    segments: list[Segment] = []
    for event in payload.get("events") or []:
        if not isinstance(event, dict):
            continue
        segment = _event_to_segment(event)
        if segment is not None:
            segments.append(segment)
    return segments


def _event_to_segment(event: dict) -> Segment | None:
    segs = event.get("segs") or []
    start_ms = float(event.get("tStartMs") or 0)
    origin = start_ms / 1000.0
    duration_ms = event.get("dDurationMs")
    event_end = origin + float(duration_ms) / 1000.0 if duration_ms is not None else None
    pieces: list[tuple[str, float]] = []
    for seg in segs:
        if not isinstance(seg, dict):
            continue
        raw = html.unescape(str(seg.get("utf8") or "")).replace("\n", " ")
        if not raw.strip():
            continue
        offset = float(seg.get("tOffsetMs") or 0) / 1000.0
        pieces.append((raw, origin + offset))
    if not pieces:
        return None

    words: list[Word] = []
    for index, (raw, piece_start) in enumerate(pieces):
        tokens = raw.split()
        if not tokens:
            continue
        if index + 1 < len(pieces):
            piece_end = pieces[index + 1][1]
        elif event_end is not None:
            piece_end = event_end
        else:
            piece_end = piece_start + 0.4 * len(tokens)
        if piece_end <= piece_start:
            piece_end = piece_start + 0.05 * len(tokens)
        step = (piece_end - piece_start) / len(tokens)
        for token_index, token in enumerate(tokens):
            text = clean_text(token)
            if not text:
                continue
            word_start = piece_start + token_index * step
            word_end = piece_start + (token_index + 1) * step
            words.append(Word(text, word_start, word_end))
    if not words:
        return None
    text = clean_text(" ".join(word.text for word in words))
    return Segment(text=text, start=words[0].start, end=words[-1].end, words=tuple(words))
