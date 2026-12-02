"""Deterministic clip scorer used when no Grok key is configured.

The five public dimensions are the same ones Grok is asked to score, so the
JSON shape does not change between offline runs and API runs. Overall score
is a weighted sum. This is a ranking heuristic, not a prediction of views.
"""

import re

from clipfinder.types import Candidate, ScoredCandidate

SCORE_WEIGHTS: dict[str, float] = {
    "hook": 0.28,
    "self_contained": 0.18,
    "payoff": 0.22,
    "emotion": 0.14,
    "quotability": 0.18,
}

HOOK_PHRASES = (
    "nobody",
    "no one",
    "secret",
    "mistake",
    "actually",
    "honestly",
    "never",
    "always",
    "stop",
    "listen",
    "imagine",
    "what if",
    "here's why",
    "here is why",
    "the truth",
    "the reason",
    "quiet part",
    "scam",
    "worst",
    "do not",
    "don't",
    "plot twist",
    "hot take",
    "unpopular",
)

PAYOFF_CUES = (
    "that's why",
    "that is why",
    "the point is",
    "which means",
    "turns out",
    "in short",
    "the answer",
    "the result",
    "the fix",
    "do this",
    "here is the",
    "here's the",
    "what changed",
    "the only thing",
)

EMOTION_WORDS = frozenset(
    {
        "love",
        "hate",
        "hates",
        "angry",
        "afraid",
        "fear",
        "crazy",
        "insane",
        "furious",
        "brilliant",
        "terrible",
        "worst",
        "best",
        "dead",
        "kill",
        "kills",
        "killed",
        "fired",
        "scam",
        "scams",
        "lie",
        "lies",
        "liar",
        "wrong",
        "stupid",
        "genius",
        "shocked",
        "shocking",
        "banned",
        "illegal",
        "failure",
        "failed",
        "obsessed",
        "ridiculous",
        "wild",
        "honest",
        "betray",
        "betrayed",
        "danger",
        "dangerous",
        "panic",
        "heartbroken",
        "awful",
        "amazing",
        "fight",
        "fights",
        "burnout",
    }
)

WEAK_STARTS = frozenset(
    {
        "and",
        "but",
        "so",
        "then",
        "well",
        "um",
        "uh",
        "like",
        "anyway",
        "also",
        "because",
        "which",
    }
)

PRONOUN_STARTS = frozenset({"he", "she", "they", "it", "this", "that"})

IMPERATIVES = frozenset({"stop", "listen", "watch", "look", "imagine", "forget", "remember", "cut"})

NUMBER_WORDS = frozenset(
    {
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "forty",
        "hundred",
        "thousand",
    }
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_TOKEN = re.compile(r"[a-z0-9']+")


def score_heuristic(candidate: Candidate) -> ScoredCandidate:
    breakdown = score_text(candidate.text, candidate.duration)
    return ScoredCandidate(
        candidate=candidate,
        score=weighted_score(breakdown),
        breakdown=breakdown,
        title=suggest_title(candidate.text),
        reason=build_reason(candidate.text, breakdown),
        scorer="heuristic",
    )


def weighted_score(breakdown: dict[str, float]) -> float:
    total = sum(breakdown[name] * weight for name, weight in SCORE_WEIGHTS.items())
    return round(max(0.0, min(1.0, total)), 4)


def score_text(text: str, duration: float) -> dict[str, float]:
    sentences = split_plain(text)
    words = _TOKEN.findall(text.lower())
    count = max(len(words), 1)
    first = sentences[0]
    last = sentences[-1]
    first_tokens = first.lower().split()
    start = _bare(first_tokens[0]) if first_tokens else ""

    hook = 0.15
    if first.endswith("?"):
        hook += 0.34
    if _has_phrase(first.lower(), HOOK_PHRASES):
        hook += 0.28
    if _has_number(first):
        hook += 0.08
    if start in IMPERATIVES:
        hook += 0.12
    if start in WEAK_STARTS:
        hook -= 0.35

    self_contained = 0.22
    seen_question = False
    answered = False
    for sentence in sentences:
        if sentence.endswith("?"):
            seen_question = True
        elif seen_question:
            answered = True
    if seen_question and answered:
        self_contained += 0.28
    elif seen_question:
        self_contained += 0.08
    if re.search(r"[.!][\"']?$", last):
        self_contained += 0.12
    if _has_number(text):
        self_contained += 0.08
    if 70 <= count <= 170:
        self_contained += 0.12
    if start in WEAK_STARTS or start in PRONOUN_STARTS:
        self_contained -= 0.22

    payoff = 0.12
    last_lower = last.lower()
    if _has_phrase(last_lower, PAYOFF_CUES):
        payoff += 0.36
    last_count = len(last.split())
    if last_count <= 12 and re.search(r"[.!]$", last):
        payoff += 0.18
    if _has_number(last):
        payoff += 0.12
    if last.endswith("!"):
        payoff += 0.10

    hits = sum(1 for word in words if word in EMOTION_WORDS)
    exclamations = min(text.count("!"), 2)
    emotion = hits / 5 + exclamations * 0.12
    words_per_second = count / max(duration, 0.1)
    if 2.2 <= words_per_second <= 3.8:
        emotion += 0.10
    elif words_per_second < 1.5:
        emotion -= 0.08

    quotability = 0.0
    for sentence in sentences:
        size = len(sentence.split())
        if not 5 <= size <= 16:
            continue
        lowered = sentence.lower()
        score = 0.35
        tokens = _TOKEN.findall(lowered)
        if _has_phrase(lowered, HOOK_PHRASES) or any(token in EMOTION_WORDS for token in tokens):
            score += 0.35
        if re.search(r"\bnot\b", lowered):
            score += 0.20
        if sentence.endswith("!"):
            score += 0.15
        elif sentence.endswith("?"):
            score += 0.10
        opener = _bare(sentence.split()[0])
        if opener not in WEAK_STARTS:
            score += 0.10
        quotability = max(quotability, score)
    if quotability == 0.0 and any(len(sentence.split()) <= 8 for sentence in sentences):
        quotability = 0.25

    raw = {
        "hook": hook,
        "self_contained": self_contained,
        "payoff": payoff,
        "emotion": emotion,
        "quotability": quotability,
    }
    return {name: round(_clip(value), 4) for name, value in raw.items()}


def suggest_title(text: str) -> str:
    sentences = split_plain(text)
    questions = [sentence for sentence in sentences if sentence.endswith("?") and len(sentence) <= 110]
    if questions:
        return _trim(questions[0], 90)
    punchy = []
    for sentence in sentences:
        size = len(sentence.split())
        if not 4 <= size <= 14:
            continue
        if _has_phrase(sentence.lower(), HOOK_PHRASES) or _has_number(sentence):
            punchy.append(sentence)
    if punchy:
        return _trim(min(punchy, key=len), 90)
    return _trim(sentences[0], 90)


def build_reason(text: str, breakdown: dict[str, float]) -> str:
    sentences = split_plain(text)
    top = _reason_dimension(breakdown)
    lead = _trim(_lead_for(top, sentences), 90)
    templates = {
        "hook": 'Opens on "{lead}" and gives the viewer a reason to stay immediately.',
        "self_contained": '"{lead}" starts a point the clip also finishes, so it can live on its own.',
        "payoff": 'Builds to a landing, and "{lead}" is the line that earns the watch.',
        "emotion": '"{lead}" carries stakes or disagreement instead of neutral narration.',
        "quotability": '"{lead}" is specific and short enough that someone would repeat it.',
    }
    return templates[top].format(lead=lead)


def split_plain(text: str) -> list[str]:
    parts = [part.strip() for part in _SENTENCE_SPLIT.split(text.strip()) if part.strip()]
    return parts or [text.strip() or "Untitled clip"]


def _reason_dimension(breakdown: dict[str, float]) -> str:
    """Prefer a hook, payoff, or emotion note when it is essentially tied for best.

    Quotability is easy to max out on a short line, so a clip that also opens
    hard should say so.
    """
    best = max(breakdown.values(), default=0.0)
    for name in ("hook", "payoff", "emotion", "self_contained", "quotability"):
        if breakdown.get(name, 0.0) >= best - 0.12:
            return name
    return "quotability"


def _lead_for(dimension: str, sentences: list[str]) -> str:
    if dimension == "payoff":
        return sentences[-1]
    if dimension == "quotability":
        short = [sentence for sentence in sentences if 4 <= len(sentence.split()) <= 16]
        if short:
            return min(short, key=len)
    return sentences[0]


def _has_phrase(text: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(phrase)}\b", text) for phrase in phrases)


def _has_number(text: str) -> bool:
    if re.search(r"\d", text):
        return True
    return bool(set(_TOKEN.findall(text.lower())) & NUMBER_WORDS)


def _bare(token: str) -> str:
    return token.lower().strip(".,!?;:\"'")


def _clip(value: float) -> float:
    return max(0.0, min(1.0, value))


def _trim(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact or "Untitled clip"
    cut = compact[: limit - 1].rsplit(" ", 1)[0]
    return (cut or compact[: limit - 1]).rstrip(".,;:") + "…"
