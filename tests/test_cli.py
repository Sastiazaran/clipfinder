import json

import pytest

from clipfinder.cli import main
from clipfinder.errors import ClipfinderError
from clipfinder.ingest import SAMPLE_TRANSCRIPT, load_transcript_file


def test_cli_writes_json_and_markdown(tmp_path) -> None:
    out = tmp_path / "out"
    code = main(
        [
            str(SAMPLE_TRANSCRIPT),
            "--top",
            "5",
            "--min",
            "30",
            "--max",
            "60",
            "--out",
            str(out),
            "--scorer",
            "heuristic",
            "--quiet",
        ]
    )
    assert code == 0
    payload = json.loads((out / "clips.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0.0"
    assert 1 <= len(payload["clips"]) <= 5
    markdown = (out / "clips.md").read_text(encoding="utf-8")
    assert "# Clipfinder" in markdown
    assert "00:" in markdown


def test_missing_input_returns_2() -> None:
    assert main([]) == 2


def test_inverted_range_returns_2(tmp_path) -> None:
    code = main(
        [
            str(SAMPLE_TRANSCRIPT),
            "--min",
            "80",
            "--max",
            "30",
            "--out",
            str(tmp_path),
            "--scorer",
            "heuristic",
            "--quiet",
        ]
    )
    assert code == 2


def test_version() -> None:
    assert main(["--version"]) == 0


def test_broken_transcript_is_a_clean_error(tmp_path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ClipfinderError):
        load_transcript_file(path)
