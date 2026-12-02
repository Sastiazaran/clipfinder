import pytest

from clipfinder.errors import ClipfinderError
from clipfinder.youtube import parse_video_id


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/embed/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://m.youtube.com/watch?v=dQw4w9WgXcQ&t=12s", "dQw4w9WgXcQ"),
    ],
)
def test_parse_video_id(value: str, expected: str) -> None:
    assert parse_video_id(value) == expected


def test_other_hosts_are_rejected() -> None:
    with pytest.raises(ClipfinderError):
        parse_video_id("https://example.com/watch?v=dQw4w9WgXcQ")
