"""Public result schema, version 1.0.0.

``clipfinder/schema.json`` is the contract the content bots validate against.
Field names here match that file. ``model`` is serialized under that name and
stored on the Python object as ``model_name`` so it does not collide with
Pydantic internals.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: Literal["1.0.0"] = "1.0.0"
TranscriptSource = Literal["youtube_captions", "whisper", "fixture", "transcript_file"]
ScorerName = Literal["heuristic", "grok"]


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ScoreBreakdown(APIModel):
    hook: float = Field(ge=0, le=1)
    self_contained: float = Field(ge=0, le=1)
    payoff: float = Field(ge=0, le=1)
    emotion: float = Field(ge=0, le=1)
    quotability: float = Field(ge=0, le=1)


class Clip(APIModel):
    rank: int = Field(ge=1)
    start: str
    end: str
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(ge=0)
    duration_seconds: float = Field(ge=0)
    title: str
    reason: str
    excerpt: str
    score: float = Field(ge=0, le=1)
    score_breakdown: ScoreBreakdown
    youtube_url: str | None
    ffmpeg_command: str | None


class SourceInfo(APIModel):
    input: str
    title: str
    video_id: str | None
    duration_seconds: float = Field(ge=0)
    language: str | None
    transcript_source: TranscriptSource
    caption_backend: str | None


class Weights(APIModel):
    hook: float
    self_contained: float
    payoff: float
    emotion: float
    quotability: float


class RunParams(APIModel):
    top: int = Field(ge=1)
    min_seconds: float = Field(gt=0)
    max_seconds: float = Field(gt=0)
    scorer: ScorerName
    model_name: str | None = Field(default=None, alias="model")
    weights: Weights
    notes: list[str]


class Stats(APIModel):
    sentence_count: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    selected_count: int = Field(ge=0)


class ClipfinderResult(APIModel):
    schema_version: Literal["1.0.0"]
    run_id: str
    source: SourceInfo
    params: RunParams
    stats: Stats
    clips: list[Clip]


def dump_result(result: ClipfinderResult) -> dict:
    """JSON-ready dict using the public field names (``model``, not ``model_name``)."""
    return result.model_dump(by_alias=True, mode="json")
