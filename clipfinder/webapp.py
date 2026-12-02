"""Small web desk: paste a YouTube URL or run the offline sample episode."""

import os
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from clipfinder import __version__
from clipfinder.errors import ClipfinderError
from clipfinder.ingest import SAMPLE_TRANSCRIPT, load_transcript_file
from clipfinder.models import ClipfinderResult
from clipfinder.pipeline import analyze
from clipfinder.youtube import language_list, load_youtube

_INDEX = (Path(__file__).resolve().parent / "web" / "index.html").read_text(encoding="utf-8")


class ClipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=500)
    top: int = Field(default=8, ge=1, le=30)
    min_seconds: float = Field(default=30, gt=0, le=180)
    max_seconds: float = Field(default=60, gt=0, le=300)
    scorer: str = "heuristic"
    language: str = Field(default="en", max_length=16)

    @model_validator(mode="after")
    def check_bounds(self) -> "ClipRequest":
        if self.scorer not in {"auto", "heuristic", "grok"}:
            raise ValueError("scorer must be auto, heuristic, or grok.")
        if self.min_seconds > self.max_seconds:
            raise ValueError("min_seconds cannot exceed max_seconds.")
        return self


def create_app() -> FastAPI:
    app = FastAPI(
        title="Clipfinder",
        version=__version__,
        description="Rank 30–60 second vertical clips from a long video.",
    )

    @app.exception_handler(ClipfinderError)
    async def handle_clipfinder_error(_request, exc: ClipfinderError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(_INDEX)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "version": __version__,
            "grok_configured": bool(os.environ.get("XAI_API_KEY", "").strip()),
        }

    @app.get("/api/demo", response_model=ClipfinderResult)
    def demo(
        top: int = Query(default=8, ge=1, le=30),
        min_seconds: float = Query(default=30, gt=0, le=180),
        max_seconds: float = Query(default=60, gt=0, le=300),
        scorer: str = Query(default="heuristic"),
    ) -> ClipfinderResult:
        _check(top, min_seconds, max_seconds, scorer)
        transcript = load_transcript_file(SAMPLE_TRANSCRIPT)
        run = analyze(
            transcript,
            input_label="sample-transcript",
            top=top,
            min_seconds=min_seconds,
            max_seconds=max_seconds,
            scorer=scorer,
        )
        return run.result

    @app.post("/api/clips", response_model=ClipfinderResult)
    def clips(body: ClipRequest) -> ClipfinderResult:
        transcript = load_youtube(body.url, language_list(body.language))
        run = analyze(
            transcript,
            input_label=body.url.strip(),
            top=body.top,
            min_seconds=body.min_seconds,
            max_seconds=body.max_seconds,
            scorer=body.scorer,
        )
        return run.result

    return app


def _check(top: int, min_seconds: float, max_seconds: float, scorer: str) -> None:
    if scorer not in {"auto", "heuristic", "grok"}:
        raise ClipfinderError("scorer must be auto, heuristic, or grok.")
    if min_seconds > max_seconds:
        raise ClipfinderError("min_seconds cannot exceed max_seconds.")
    if top < 1:
        raise ClipfinderError("top must be at least 1.")


app = create_app()
