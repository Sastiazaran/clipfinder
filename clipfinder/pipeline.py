"""Run windowing, scoring, and selection for one transcript."""

import uuid
from dataclasses import dataclass

from clipfinder.commands import clip_command, youtube_watch_url
from clipfinder.errors import ClipfinderError
from clipfinder.heuristic import SCORE_WEIGHTS
from clipfinder.models import (
    SCHEMA_VERSION,
    Clip,
    ClipfinderResult,
    RunParams,
    ScoreBreakdown,
    SourceInfo,
    Stats,
    Weights,
)
from clipfinder.scoring import score_candidates
from clipfinder.sentences import split_sentences
from clipfinder.timestamps import format_timestamp, quantize
from clipfinder.types import ScoredCandidate, Transcript
from clipfinder.windows import build_candidates, select_non_overlapping

_EXCERPT_LIMIT = 1500


@dataclass(frozen=True)
class Run:
    result: ClipfinderResult
    transcript: Transcript
    scored: list[ScoredCandidate]
    selected: list[ScoredCandidate]
    run_id: str


def analyze(
    transcript: Transcript,
    *,
    input_label: str,
    top: int = 8,
    min_seconds: float = 30,
    max_seconds: float = 60,
    scorer: str = "auto",
    model: str | None = None,
    include_ffmpeg: bool = True,
    media_path: str | None = None,
    client=None,
    run_id: str | None = None,
) -> Run:
    if top < 1:
        raise ClipfinderError("--top must be at least 1.")
    if min_seconds <= 0 or max_seconds < min_seconds:
        raise ClipfinderError("--min must be > 0 and cannot exceed --max.")

    sentences = split_sentences(transcript.words())
    candidates = build_candidates(sentences, min_seconds, max_seconds)
    scored, pool, used_scorer, notes, used_model = score_candidates(
        candidates,
        mode=scorer,
        model=model,
        client=client,
    )
    selected = select_non_overlapping(pool, top) if pool else []
    if not selected and not any("No candidate" in note for note in notes):
        notes.append("No candidate window fit the requested duration.")

    identifier = run_id or uuid.uuid4().hex
    clips = [
        _to_clip(
            item,
            rank,
            transcript,
            include_ffmpeg=include_ffmpeg,
            media_path=media_path,
        )
        for rank, item in enumerate(selected, start=1)
    ]
    result = ClipfinderResult(
        schema_version=SCHEMA_VERSION,
        run_id=identifier,
        source=SourceInfo(
            input=input_label,
            title=transcript.title,
            video_id=transcript.video_id,
            duration_seconds=quantize(transcript.duration_seconds),
            language=transcript.language,
            transcript_source=transcript.transcript_source,
            caption_backend=transcript.caption_backend,
        ),
        params=RunParams(
            top=top,
            min_seconds=float(min_seconds),
            max_seconds=float(max_seconds),
            scorer=used_scorer,
            model_name=used_model,
            weights=Weights(**SCORE_WEIGHTS),
            notes=notes,
        ),
        stats=Stats(
            sentence_count=len(sentences),
            candidate_count=len(candidates),
            selected_count=len(clips),
        ),
        clips=clips,
    )
    return Run(
        result=result,
        transcript=transcript,
        scored=scored,
        selected=selected,
        run_id=identifier,
    )


def _to_clip(
    item: ScoredCandidate,
    rank: int,
    transcript: Transcript,
    *,
    include_ffmpeg: bool,
    media_path: str | None,
) -> Clip:
    start = quantize(item.candidate.start)
    end = quantize(max(item.candidate.end, item.candidate.start))
    breakdown = ScoreBreakdown(**item.breakdown)
    command = None
    if include_ffmpeg:
        command = clip_command(
            rank=rank,
            start=start,
            end=end,
            video_id=transcript.video_id,
            media_path=media_path,
        )
    return Clip(
        rank=rank,
        start=format_timestamp(start),
        end=format_timestamp(end),
        start_seconds=start,
        end_seconds=end,
        duration_seconds=round(end - start, 3),
        title=item.title,
        reason=item.reason,
        excerpt=_excerpt(item.candidate.text),
        score=item.score,
        score_breakdown=breakdown,
        youtube_url=youtube_watch_url(transcript.video_id, start) if transcript.video_id else None,
        ffmpeg_command=command,
    )


def _excerpt(text: str) -> str:
    compact = " ".join(text.split())
    if len(compact) <= _EXCERPT_LIMIT:
        return compact
    cut = compact[: _EXCERPT_LIMIT - 1].rsplit(" ", 1)[0]
    return (cut or compact[: _EXCERPT_LIMIT - 1]) + "…"
