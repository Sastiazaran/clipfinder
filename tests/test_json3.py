import pytest

from clipfinder.json3 import parse_json3


def test_json3_keeps_word_times_and_skips_blank_events() -> None:
    payload = {
        "events": [
            {
                "tStartMs": 0,
                "dDurationMs": 1500,
                "segs": [
                    {"utf8": "What if "},
                    {"utf8": "everything", "tOffsetMs": 400},
                ],
            },
            {"tStartMs": 1500, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 2000, "segs": [{"utf8": "don&#39;t stop"}]},
        ]
    }
    segments = parse_json3(payload)
    assert len(segments) == 2
    assert segments[0].text == "What if everything"
    assert [word.text for word in segments[0].words] == ["What", "if", "everything"]
    assert segments[0].end == pytest.approx(1.5)
    assert segments[1].text == "don't stop"
