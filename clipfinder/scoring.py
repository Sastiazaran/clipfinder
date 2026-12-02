"""Choose the heuristic or Grok, and keep the Grok call on a diverse shortlist.

Grok scores at most 32 windows. They are picked by the heuristic with an
overlap penalty, so the request covers the video instead of 32 phrasings of
the same minute. ``--scorer grok`` fails if the API fails. ``--scorer auto``
falls back to the heuristic and says so in ``params.notes``.
"""

import os

import httpx

from clipfinder.errors import ClipfinderError
from clipfinder.grok import DEFAULT_BASE_URL, DEFAULT_MODEL, score_with_grok
from clipfinder.heuristic import score_heuristic
from clipfinder.types import Candidate, ScoredCandidate
from clipfinder.windows import overlaps

_SHORTLIST = 32


def score_candidates(
    candidates: list[Candidate],
    *,
    mode: str,
    model: str | None,
    client: httpx.Client | None = None,
) -> tuple[list[ScoredCandidate], list[ScoredCandidate], str, list[str], str | None]:
    """Return ``(all_scored, selection_pool, scorer, notes, model)``.

    ``selection_pool`` is what non-overlap selection should see. When Grok
    ran, that pool is the shortlist it scored, so a window Grok never saw
    cannot outrank one it did just because the two scales differ.
    ``all_scored`` still contains every candidate, for the warehouse export.
    """
    if mode not in {"auto", "heuristic", "grok"}:
        raise ClipfinderError("scorer must be auto, heuristic, or grok.")
    if not candidates:
        note = "No candidate window fit the requested duration."
        return [], [], "heuristic", [note], None

    heuristic = [score_heuristic(candidate) for candidate in candidates]
    api_key = os.environ.get("XAI_API_KEY", "").strip()
    if mode == "heuristic" or (mode == "auto" and not api_key):
        notes = []
        if mode == "auto":
            notes.append("XAI_API_KEY is not set; used the heuristic scorer.")
        return heuristic, heuristic, "heuristic", notes, None
    if not api_key:
        raise ClipfinderError("Scorer 'grok' requires XAI_API_KEY.")

    chosen_model = (model or os.environ.get("XAI_MODEL") or DEFAULT_MODEL).strip()
    base_url = (os.environ.get("XAI_BASE_URL") or DEFAULT_BASE_URL).strip()
    shortlisted = shortlist(heuristic, _SHORTLIST)
    owns_client = client is None
    http = client or httpx.Client(timeout=90.0)
    try:
        grok_scored, notes = score_with_grok(
            [item.candidate for item in shortlisted],
            model=chosen_model,
            client=http,
            api_key=api_key,
            base_url=base_url,
        )
    except ClipfinderError as exc:
        if mode == "grok":
            raise
        notes = [f"Grok scoring failed ({exc}); used the heuristic scorer."]
        return heuristic, heuristic, "heuristic", notes, None
    finally:
        if owns_client:
            http.close()

    merged = _merge(heuristic, grok_scored)
    return merged, grok_scored, "grok", notes, chosen_model


def shortlist(scored: list[ScoredCandidate], limit: int) -> list[ScoredCandidate]:
    """Best non-overlapping windows first, then other high scores until ``limit``.

    The first pass spreads the request across the video. The fill pass lets
    Grok choose a tighter cut of a moment the heuristic already liked.
    """
    ordered = sorted(scored, key=lambda item: (-item.score, item.candidate.start))
    picked: list[ScoredCandidate] = []
    for item in ordered:
        if any(overlaps(item.candidate, kept.candidate) for kept in picked):
            continue
        picked.append(item)
        if len(picked) == limit:
            return picked
    seen = {id(item) for item in picked}
    for item in ordered:
        if id(item) in seen:
            continue
        picked.append(item)
        if len(picked) == limit:
            break
    return picked


def _merge(heuristic: list[ScoredCandidate], grok_scored: list[ScoredCandidate]) -> list[ScoredCandidate]:
    by_span = {_span(item): item for item in grok_scored}
    return [by_span.get(_span(item), item) for item in heuristic]


def _span(item: ScoredCandidate) -> tuple[float, float]:
    return (round(item.candidate.start, 3), round(item.candidate.end, 3))
