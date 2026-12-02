from clipfinder.heuristic import SCORE_WEIGHTS, score_heuristic
from clipfinder.types import Candidate

HOOK = (
    "What if everything you know about virality is wrong? "
    "Nobody tells you the truth. Here is the mistake that kills retention!"
)
FLAT = "And then we continued with the process and the process continued over time as the team did the tasks."


def _candidate(text: str) -> Candidate:
    return Candidate(start=0, end=12, text=text)


def test_hook_outranks_a_flat_update() -> None:
    high = score_heuristic(_candidate(HOOK))
    low = score_heuristic(_candidate(FLAT))
    assert high.score > low.score + 0.2
    assert high.breakdown["hook"] > low.breakdown["hook"]


def test_score_is_deterministic_and_bounded() -> None:
    first = score_heuristic(_candidate(HOOK))
    second = score_heuristic(_candidate(HOOK))
    assert first == second
    assert set(first.breakdown) == set(SCORE_WEIGHTS)
    assert 0 <= first.score <= 1
    for value in first.breakdown.values():
        assert 0 <= value <= 1
    assert first.title
    assert first.reason.endswith(".")


def test_weights_sum_to_one() -> None:
    assert abs(sum(SCORE_WEIGHTS.values()) - 1) < 1e-9
