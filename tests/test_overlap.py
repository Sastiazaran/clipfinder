import pytest

from clipfinder.errors import ClipfinderError
from clipfinder.heuristic import SCORE_WEIGHTS
from clipfinder.types import Candidate, ScoredCandidate
from clipfinder.windows import select_non_overlapping


def _scored(start: float, end: float, score: float) -> ScoredCandidate:
    return ScoredCandidate(
        candidate=Candidate(start=start, end=end, text="A complete line."),
        score=score,
        breakdown={name: 0.5 for name in SCORE_WEIGHTS},
        title="Title",
        reason="Reason.",
        scorer="heuristic",
    )


def test_higher_score_wins_and_touching_edges_are_kept() -> None:
    chosen = select_non_overlapping(
        [
            _scored(0, 40, 0.9),
            _scored(20, 60, 0.95),
            _scored(60, 100, 0.5),
        ],
        top=2,
    )
    spans = [(item.candidate.start, item.candidate.end) for item in chosen]
    assert spans == [(20, 60), (60, 100)]


def test_top_limits_the_list() -> None:
    items = [_scored(0, 30, 0.9), _scored(30, 60, 0.8), _scored(60, 90, 0.7)]
    assert len(select_non_overlapping(items, top=2)) == 2


def test_top_must_be_at_least_one() -> None:
    with pytest.raises(ClipfinderError):
        select_non_overlapping([], 0)
