import pytest

from clipfinder.timestamps import format_timestamp, parse_timestamp, quantize


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "00:00:00.000"),
        (1.5, "00:00:01.500"),
        (3661.25, "01:01:01.250"),
        (7322.009, "02:02:02.009"),
        (360000, "100:00:00.000"),
        (0.9996, "00:00:01.000"),
    ],
)
def test_format_and_parse_roundtrip(seconds: float, text: str) -> None:
    assert format_timestamp(seconds) == text
    assert parse_timestamp(text) == quantize(seconds)


def test_negative_timestamp_is_rejected() -> None:
    with pytest.raises(ValueError):
        format_timestamp(-0.01)
    with pytest.raises(ValueError):
        parse_timestamp("not-a-time")
