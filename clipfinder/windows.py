"""Build 30–60s candidate windows and keep a non-overlapping set.

Candidates may overlap. The published list must not: two bots cutting the
same video should not be handed the same moment twice.
"""

from clipfinder.errors import ClipfinderError
from clipfinder.types import Candidate, ScoredCandidate, Sentence

# Cuts that merely touch, or share a few dozen milliseconds of rounding, are
# not overlaps. A real shared second is.
BOUNDARY_EPSILON = 0.05


def build_candidates(
    sentences: list[Sentence],
    min_seconds: float,
    max_seconds: float,
) -> list[Candidate]:
    if min_seconds <= 0 or max_seconds < min_seconds:
        raise ClipfinderError("min duration must be > 0 and cannot exceed max duration.")
    units = _units(sentences, max_seconds)
    candidates: list[Candidate] = []
    seen: set[tuple[float, float]] = set()
    for start_index in range(len(units)):
        for end_index in range(start_index, len(units)):
            start = units[start_index].start
            end = units[end_index].end
            duration = end - start
            if duration < min_seconds - 1e-6:
                continue
            if duration > max_seconds + 1e-6:
                break
            key = (round(start, 3), round(end, 3))
            if key in seen:
                continue
            seen.add(key)
            text = " ".join(unit.text for unit in units[start_index : end_index + 1]).strip()
            if not text:
                continue
            candidates.append(Candidate(start=start, end=end, text=text))
    return candidates


def select_non_overlapping(
    items: list[ScoredCandidate],
    top: int,
    *,
    epsilon: float = BOUNDARY_EPSILON,
) -> list[ScoredCandidate]:
    """Greedy pick: highest score first, skipping anything that overlaps a keeper.

    Ties break toward the earlier window so the same transcript always yields
    the same list.
    """
    if top < 1:
        raise ClipfinderError("top must be at least 1.")
    ordered = sorted(
        items,
        key=lambda item: (-item.score, item.candidate.start, item.candidate.end),
    )
    chosen: list[ScoredCandidate] = []
    for item in ordered:
        if any(_overlaps(item.candidate, kept.candidate, epsilon) for kept in chosen):
            continue
        chosen.append(item)
        if len(chosen) == top:
            break
    return chosen


def overlaps(left: Candidate, right: Candidate, epsilon: float = BOUNDARY_EPSILON) -> bool:
    return _overlaps(left, right, epsilon)


def _overlaps(left: Candidate, right: Candidate, epsilon: float) -> bool:
    return left.start < right.end - epsilon and right.start < left.end - epsilon


def _units(sentences: list[Sentence], max_seconds: float) -> list[Sentence]:
    units: list[Sentence] = []
    for sentence in sentences:
        if sentence.duration <= max_seconds + 1e-6:
            units.append(sentence)
            continue
        units.extend(_split_long(sentence, max_seconds))
    return units


def _split_long(sentence: Sentence, max_seconds: float) -> list[Sentence]:
    """Break a sentence longer than the max clip on word boundaries."""
    groups: list[list] = []
    buffer: list = []
    for word in sentence.words:
        if buffer and word.end - buffer[0].start > max_seconds:
            groups.append(buffer)
            buffer = [word]
        else:
            buffer.append(word)
    if buffer:
        groups.append(buffer)
    units: list[Sentence] = []
    for group in groups:
        start = group[0].start
        end = group[-1].end
        if end - start > max_seconds + 1e-6:
            continue
        text = " ".join(word.text for word in group).strip()
        if text:
            units.append(Sentence(text=text, start=start, end=end, words=tuple(group)))
    return units
