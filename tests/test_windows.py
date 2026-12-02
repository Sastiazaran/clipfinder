import pytest

from clipfinder.errors import ClipfinderError
from clipfinder.sentences import split_sentences
from clipfinder.types import Sentence, Word
from clipfinder.windows import build_candidates


def _sentences(count: int, each: float = 5.0) -> list[Sentence]:
    sentences = []
    cursor = 0.0
    for index in range(count):
        start = cursor
        end = cursor + each
        sentences.append(
            Sentence(
                text=f"Sentence {index} ends here.",
                start=start,
                end=end,
                words=(),
            )
        )
        cursor = end
    return sentences


def test_candidates_stay_in_range_and_snap_to_sentences() -> None:
    sentences = _sentences(16)
    candidates = build_candidates(sentences, 30, 60)
    starts = {sentence.start for sentence in sentences}
    ends = {sentence.end for sentence in sentences}
    assert candidates
    for candidate in candidates:
        assert 30 <= candidate.duration <= 60
        assert candidate.start in starts
        assert candidate.end in ends
        assert candidate.text.startswith("Sentence")
        assert candidate.text.endswith("here.")


def test_short_transcript_yields_no_windows() -> None:
    assert build_candidates(_sentences(3), 30, 60) == []


def test_long_sentence_splits_on_word_boundaries() -> None:
    words = tuple(Word(f"w{index}", float(index), float(index + 1)) for index in range(90))
    sentence = Sentence(
        text=" ".join(word.text for word in words) + ".",
        start=0,
        end=90,
        words=words,
    )
    candidates = build_candidates([sentence], 30, 60)
    assert candidates
    for candidate in candidates:
        assert 30 <= candidate.duration <= 60
        assert candidate.start == int(candidate.start)
        assert candidate.end == int(candidate.end)


def test_min_cannot_exceed_max() -> None:
    with pytest.raises(ClipfinderError):
        build_candidates(_sentences(4), 60, 30)


def test_pause_splits_unpunctuated_speech() -> None:
    words = [
        Word("we", 0.0, 0.4),
        Word("kept", 0.4, 0.8),
        Word("talking", 0.8, 1.3),
        Word("about", 1.3, 1.8),
        Word("cables", 1.8, 2.4),
        Word("then", 3.4, 3.8),
        Word("lunch", 3.8, 4.2),
        Word("arrived", 4.2, 4.8),
    ]
    sentences = split_sentences(words)
    assert len(sentences) == 2
    assert sentences[0].text.startswith("we")
    assert sentences[1].text.startswith("then")


def test_abbreviation_is_not_a_sentence_end() -> None:
    words = [
        Word("Dr.", 0.0, 0.3),
        Word("Patel", 0.3, 0.8),
        Word("stayed", 0.8, 1.3),
        Word("late.", 1.3, 1.8),
    ]
    sentences = split_sentences(words)
    assert len(sentences) == 1
    assert sentences[0].text.startswith("Dr.")


def test_punctuated_fragment_stays_its_own_sentence() -> None:
    words = [
        Word("Eleven.", 0.0, 1.2),
        Word("Here", 1.5, 1.8),
        Word("is", 1.8, 2.1),
        Word("more.", 2.1, 2.6),
    ]
    sentences = split_sentences(words)
    assert sentences[0].text == "Eleven."
