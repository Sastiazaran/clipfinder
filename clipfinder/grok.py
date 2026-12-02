"""Score a shortlist of candidates with the xAI API.

The call uses the OpenAI-compatible chat completions endpoint at
``https://api.x.ai/v1/chat/completions``. The key is read by the caller from
``XAI_API_KEY`` and is never written into errors or logs.
"""

import json
import re
from collections.abc import Sequence

import httpx

from clipfinder.errors import ClipfinderError
from clipfinder.heuristic import SCORE_WEIGHTS, build_reason, score_heuristic, suggest_title, weighted_score
from clipfinder.types import Candidate, ScoredCandidate

DEFAULT_MODEL = "grok-4.7"
DEFAULT_BASE_URL = "https://api.x.ai/v1"
_BATCH_SIZE = 8

_SYSTEM = """You score candidate clips cut from a long video for a vertical short
(YouTube Shorts or TikTok), 30 to 60 seconds.

Score each candidate from 0 to 1 on exactly these dimensions:
- hook: the opening earns attention immediately
- self_contained: a viewer who sees only this clip understands the point
- payoff: it lands a conclusion, reveal, or punchline
- emotion: stakes, surprise, disagreement, or feeling
- quotability: a line people would repeat or screenshot

Also write:
- title: a hook line of at most 12 words, no hashtags
- reason: one sentence on why this cut works

Return JSON only, with this shape:
{"clips":[{"id":"c0","title":"...","reason":"...","hook":0.0,"self_contained":0.0,
"payoff":0.0,"emotion":0.0,"quotability":0.0}]}

Copy each id exactly. Do not invent candidates.
Prefer a clip that stands alone over one that needs the rest of the video."""


def score_with_grok(
    candidates: Sequence[Candidate],
    *,
    model: str,
    client: httpx.Client,
    api_key: str,
    base_url: str = DEFAULT_BASE_URL,
) -> tuple[list[ScoredCandidate], list[str]]:
    """Score ``candidates`` in batches. Missing rows fall back per clip."""
    if not api_key.strip():
        raise ClipfinderError("Scorer 'grok' requires XAI_API_KEY.")
    notes: list[str] = []
    scored: list[ScoredCandidate] = []
    indexed = list(enumerate(candidates))
    for batch in _chunks(indexed, _BATCH_SIZE):
        scored.extend(
            _score_batch(
                batch,
                model=model,
                client=client,
                api_key=api_key,
                base_url=base_url.rstrip("/"),
                notes=notes,
            )
        )
    return scored, notes


def _score_batch(
    batch: list[tuple[int, Candidate]],
    *,
    model: str,
    client: httpx.Client,
    api_key: str,
    base_url: str,
    notes: list[str],
) -> list[ScoredCandidate]:
    payload = {
        "clips": [
            {
                "id": f"c{index}",
                "duration_seconds": round(candidate.duration, 3),
                "transcript": candidate.text[:1800],
            }
            for index, candidate in batch
        ]
    }
    response = _post(client, base_url, api_key, model, payload)
    content = _message_content(response)
    try:
        parsed = _extract_json(content)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ClipfinderError("Grok returned a response that was not JSON.") from exc
    rows = {str(row.get("id")): row for row in parsed.get("clips") or [] if isinstance(row, dict)}
    scored: list[ScoredCandidate] = []
    for index, candidate in batch:
        row = rows.get(f"c{index}")
        if row is None:
            notes.append(f"Grok omitted candidate c{index}; that window kept the heuristic score.")
            scored.append(score_heuristic(candidate))
            continue
        try:
            scored.append(_from_row(candidate, row))
        except (TypeError, ValueError):
            notes.append(f"Grok returned an unusable score for c{index}; used the heuristic.")
            scored.append(score_heuristic(candidate))
    return scored


def _from_row(candidate: Candidate, row: dict) -> ScoredCandidate:
    breakdown = {name: _coerce_unit(row[name]) for name in SCORE_WEIGHTS}
    title = _one_line(str(row.get("title") or "")) or suggest_title(candidate.text)
    reason = _one_line(str(row.get("reason") or "")) or build_reason(candidate.text, breakdown)
    return ScoredCandidate(
        candidate=candidate,
        score=weighted_score(breakdown),
        breakdown=breakdown,
        title=_trim_field(title, 120),
        reason=_trim_field(reason, 280),
        scorer="grok",
    )


def _post(
    client: httpx.Client,
    base_url: str,
    api_key: str,
    model: str,
    user_payload: dict,
) -> httpx.Response:
    url = f"{base_url}/chat/completions"
    try:
        response = client.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": _SYSTEM},
                    {"role": "user", "content": json.dumps(user_payload)},
                ],
            },
        )
    except httpx.HTTPError as exc:
        raise ClipfinderError(f"Grok request failed ({exc.__class__.__name__}).") from exc
    if response.status_code in {401, 403}:
        raise ClipfinderError(f"Grok rejected XAI_API_KEY (HTTP {response.status_code}).")
    if response.status_code >= 400:
        raise ClipfinderError(f"Grok request failed with HTTP {response.status_code}.")
    return response


def _message_content(response: httpx.Response) -> str:
    try:
        body = response.json()
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ClipfinderError("Grok returned a response that was not JSON.") from exc


def _extract_json(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise TypeError("expected a JSON object")
    return parsed


def _coerce_unit(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise TypeError("score is not a number")
    number = float(value)
    if 1.0 < number <= 100.0:
        number /= 100.0
    if number < 0.0 or number > 1.0:
        raise ValueError("score out of range")
    return round(number, 4)


def _one_line(value: str) -> str:
    return " ".join(value.split())


def _trim_field(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    cut = value[: limit - 1].rsplit(" ", 1)[0]
    return (cut or value[: limit - 1]).rstrip(".,;:") + "…"


def _chunks(items: list, size: int):
    for index in range(0, len(items), size):
        yield items[index : index + size]
