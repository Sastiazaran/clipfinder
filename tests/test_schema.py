import json

import jsonschema
import pytest

from clipfinder.models import dump_result
from clipfinder.paths import SCHEMA_PATH
from clipfinder.timestamps import parse_timestamp


def _schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def test_schema_itself_is_valid() -> None:
    schema = _schema()
    jsonschema.Draft202012Validator.check_schema(schema)


def test_sample_result_matches_schema_and_does_not_overlap(sample_run) -> None:
    schema = _schema()
    payload = dump_result(sample_run.result)
    jsonschema.validate(payload, schema)

    clips = sample_run.result.clips
    assert 4 <= len(clips) <= 8
    assert [clip.rank for clip in clips] == list(range(1, len(clips) + 1))
    scores = [clip.score for clip in clips]
    assert scores == sorted(scores, reverse=True)

    for clip in clips:
        assert parse_timestamp(clip.start) == clip.start_seconds
        assert parse_timestamp(clip.end) == clip.end_seconds
        assert clip.duration_seconds == round(clip.end_seconds - clip.start_seconds, 3)
        assert 30 <= clip.duration_seconds <= 60
        assert clip.ffmpeg_command
        assert "scale=1080:1920" in clip.ffmpeg_command
        assert clip.youtube_url is None

    ordered = sorted(clips, key=lambda clip: clip.start_seconds)
    for earlier, later in zip(ordered, ordered[1:]):
        assert earlier.end_seconds <= later.start_seconds + 0.05

    top = clips[0].excerpt.lower()
    assert "eleven seconds" in top
    assert "shared drive" not in top
    assert "production meeting" not in top
    bottom = clips[-1].excerpt.lower()
    assert "shared drive" in bottom or "tracker" in bottom or "logistics" in bottom


def test_schema_rejects_a_clip_missing_rank(sample_run) -> None:
    payload = dump_result(sample_run.result)
    del payload["clips"][0]["rank"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(payload, _schema())


def test_markdown_names_the_episode(sample_run) -> None:
    from clipfinder.render import render_markdown

    markdown = render_markdown(sample_run.result)
    assert "# Clipfinder" in markdown
    assert "The eleven-second rule" in markdown
    assert "## 1." in markdown
    assert "```bash" in markdown
