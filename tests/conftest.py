import pytest

from clipfinder.ingest import SAMPLE_TRANSCRIPT, load_transcript_file
from clipfinder.pipeline import analyze


@pytest.fixture(autouse=True)
def _offline_scorer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must not call Grok, even if the developer shell has a key."""
    monkeypatch.delenv("XAI_API_KEY", raising=False)


@pytest.fixture(scope="session")
def sample_run():
    transcript = load_transcript_file(SAMPLE_TRANSCRIPT)
    return analyze(
        transcript,
        input_label="sample-transcript",
        top=8,
        min_seconds=30,
        max_seconds=60,
        scorer="heuristic",
        run_id="a" * 32,
    )
