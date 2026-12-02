"""Internal transcript and candidate types.

These stay as dataclasses. The JSON file the content bots read is the
Pydantic model in ``clipfinder.models``.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class Segment:
    text: str
    start: float
    end: float
    words: tuple[Word, ...]


@dataclass(frozen=True)
class Transcript:
    title: str
    transcript_source: str
    language: str | None
    segments: tuple[Segment, ...]
    video_id: str | None = None
    duration_hint: float | None = None
    caption_backend: str | None = None

    @property
    def duration_seconds(self) -> float:
        last = self.segments[-1].end if self.segments else 0.0
        hint = self.duration_hint or 0.0
        return max(last, hint)

    def words(self) -> tuple[Word, ...]:
        return tuple(word for segment in self.segments for word in segment.words)


@dataclass(frozen=True)
class Sentence:
    text: str
    start: float
    end: float
    words: tuple[Word, ...]

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class Candidate:
    start: float
    end: float
    text: str

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class ScoredCandidate:
    candidate: Candidate
    score: float
    breakdown: dict[str, float]
    title: str
    reason: str
    scorer: str
