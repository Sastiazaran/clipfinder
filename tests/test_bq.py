import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from clipfinder.bq import build_rows, write_run
from clipfinder.errors import ClipfinderError

ROOT = Path(__file__).resolve().parents[1]


class _FakeClient:
    def __init__(self, errors=None) -> None:
        self.calls: list[tuple[str, list[dict]]] = []
        self._errors = errors or []

    def insert_rows_json(self, table: str, rows: list[dict]) -> list:
        self.calls.append((table, rows))
        return self._errors


def test_disabled_export_does_not_touch_the_client(sample_run) -> None:
    client = _FakeClient()
    assert write_run(sample_run, project="p", dataset="clipfinder", client=client, enabled=False) is None
    assert client.calls == []


def test_rows_match_the_sql_and_use_the_injected_clock(sample_run) -> None:
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    rows = build_rows(sample_run, now=moment)
    sql = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
    for table, table_rows in rows.items():
        assert table_rows
        assert set(table_rows[0]) == _columns(sql, table)
    assert rows["transcripts"][0]["ingested_at"] == "2026-01-02T03:04:05+00:00"
    assert rows["transcripts"][0]["run_id"] == "a" * 32
    selected = [row for row in rows["candidates"] if row["selected"]]
    assert selected
    assert selected[0]["rank"] == 1
    assert "hook" in selected[0]
    unselected = [row for row in rows["candidates"] if not row["selected"]]
    if unselected:
        assert unselected[0]["rank"] is None

    client = _FakeClient()
    write_run(
        sample_run,
        project="demo",
        dataset="clipfinder",
        client=client,
        enabled=True,
        now=moment,
    )
    assert [call[0] for call in client.calls] == [
        "demo.clipfinder.transcripts",
        "demo.clipfinder.candidates",
    ]


def test_insert_errors_name_the_schema_file(sample_run) -> None:
    client = _FakeClient(errors=[{"errors": [{"reason": "notFound"}]}])
    with pytest.raises(ClipfinderError, match="schema.sql"):
        write_run(sample_run, project="demo", dataset="clipfinder", client=client, enabled=True)


def _columns(sql: str, table: str) -> set[str]:
    match = re.search(
        rf"CREATE TABLE IF NOT EXISTS `your_project\.clipfinder\.{table}` \((.*?)\n\)",
        sql,
        re.S,
    )
    assert match is not None, table
    names = set()
    for line in match.group(1).splitlines():
        stripped = line.strip().rstrip(",")
        if not stripped or stripped.startswith("--"):
            continue
        names.add(stripped.split()[0])
    return names
