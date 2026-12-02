import json

import httpx
import pytest

from clipfinder.errors import ClipfinderError
from clipfinder.grok import score_with_grok
from clipfinder.heuristic import SCORE_WEIGHTS
from clipfinder.scoring import score_candidates
from clipfinder.types import Candidate

_TEXT = (
    "What if the best moment is the one you buried? "
    "Nobody tells you this, but viewers decide in eleven seconds."
)


def _candidate() -> Candidate:
    return Candidate(start=0, end=40, text=_TEXT)


def _ok(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    assert request.url.path.endswith("/chat/completions")
    assert request.headers["authorization"] == "Bearer test-key"
    assert body["model"] == "grok-4.7"
    assert body["temperature"] == 0
    user = json.loads(body["messages"][1]["content"])
    clips = [
        {
            "id": item["id"],
            "title": "A tighter hook",
            "reason": "It lands the point in one breath.",
            "hook": 0.9,
            "self_contained": 0.8,
            "payoff": 0.7,
            "emotion": 0.4,
            "quotability": 0.6,
        }
        for item in user["clips"]
    ]
    content = "```json\n" + json.dumps({"clips": clips}) + "\n```"
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_grok_scores_are_weighted_and_the_key_stays_out_of_band(monkeypatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "test-key")
    client = httpx.Client(transport=httpx.MockTransport(_ok))
    _scored, pool, name, _notes, model = score_candidates(
        [_candidate()],
        mode="grok",
        model=None,
        client=client,
    )
    assert name == "grok"
    assert model == "grok-4.7"
    assert pool[0].title == "A tighter hook"
    assert pool[0].scorer == "grok"
    expected = round(sum(pool[0].breakdown[key] * SCORE_WEIGHTS[key] for key in SCORE_WEIGHTS), 4)
    assert pool[0].score == expected
    assert pool[0].score == 0.714


def test_unauthorized_error_does_not_echo_the_key() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "nope"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ClipfinderError) as excinfo:
        score_with_grok(
            [_candidate()],
            model="grok-4.7",
            client=client,
            api_key="super-secret-key",
        )
    message = str(excinfo.value)
    assert "super-secret-key" not in message
    assert "401" in message


def test_auto_falls_back_when_grok_fails(monkeypatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "test-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    _scored, pool, name, notes, model = score_candidates(
        [_candidate()],
        mode="auto",
        model=None,
        client=client,
    )
    assert name == "heuristic"
    assert model is None
    assert pool[0].scorer == "heuristic"
    assert any("Grok" in note for note in notes)


def test_grok_mode_does_not_hide_a_failure(monkeypatch) -> None:
    monkeypatch.setenv("XAI_API_KEY", "test-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ClipfinderError):
        score_candidates([_candidate()], mode="grok", model=None, client=client)


def test_grok_without_a_key_does_not_call_the_network() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("network")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ClipfinderError, match="XAI_API_KEY"):
        score_candidates([_candidate()], mode="grok", model=None, client=client)
