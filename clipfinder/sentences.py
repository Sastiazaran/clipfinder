"""Group timestamped words into sentences.

Snapping a clip to a sentence keeps it from starting or ending mid-thought.
Captions often omit periods, so a long pause or a very long unpunctuated run
is also treated as a boundary.
"""

import re

from clipfinder.types import Sentence, Word

# A real breath between captions, not the tiny gap inside a phrase.
PAUSE_SECONDS = 0.65
# Don't let a missing period glue a whole video into one sentence.
MAX_UNPUNCTUATED_SECONDS = 18.0
_TRAIL = re.compile(r"[.!?…][\"')\]]*$")
_ABBREV = re.compile(
    r"^(?:mr|mrs|ms|dr|prof|sr|jr|st|vs|etc|e\.g|i\.e|u\.s|u\.k)\.$",
    re.IGNORECASE,
)
_INITIAL = re.compile(r"^[A-Za-z]\.$")


def is_terminal(token: str) -> bool:
    word = token.strip()
    if not word:
        return False
    bare = re.sub(r"[\"')\]]+$", "", word)
    if bare.endswith("..."):
        return True
    if _ABBREV.match(bare) or _INITIAL.match(bare):
        return False
    return _TRAIL.search(word) is not None


def split_sentences(words: tuple[Word, ...] | list[Word]) -> list[Sentence]:
    if not words:
        return []
    sentences: list[Sentence] = []
    buffer: list[Word] = []
    for index, word in enumerate(words):
        buffer.append(word)
        boundary = is_terminal(word.text)
        if not boundary and index + 1 < len(words):
            gap = words[index + 1].start - word.end
            spoken = word.end - buffer[0].start
            if gap >= PAUSE_SECONDS and spoken >= 2.0:
                boundary = True
            elif spoken >= MAX_UNPUNCTUATED_SECONDS:
                boundary = True
        if boundary:
            sentences.append(_sentence(buffer))
            buffer = []
    if buffer:
        sentences.append(_sentence(buffer))
    return _merge_fragments(sentences)


def _sentence(words: list[Word]) -> Sentence:
    text = " ".join(word.text for word in words).strip()
    return Sentence(text=text, start=words[0].start, end=words[-1].end, words=tuple(words))


def _merge_fragments(sentences: list[Sentence]) -> list[Sentence]:
    """Pull a tiny non-sentence fragment into the following sentence.

    Punctuated fragments such as "Eleven." stay put. They are often the punch.
    """
    merged: list[Sentence] = []
    index = 0
    while index < len(sentences):
        current = sentences[index]
        while (
            index + 1 < len(sentences)
            and current.duration < 1.2
            and current.words
            and not is_terminal(current.words[-1].text)
        ):
            index += 1
            current = _join(current, sentences[index])
        merged.append(current)
        index += 1
    return merged


def _join(left: Sentence, right: Sentence) -> Sentence:
    words = left.words + right.words
    text = f"{left.text} {right.text}".strip()
    return Sentence(text=text, start=left.start, end=right.end, words=words)
