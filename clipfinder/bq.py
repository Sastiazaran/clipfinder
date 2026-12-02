"""Optional BigQuery export. Off unless a caller passes ``enabled=True``.

No credentials are required to import this module. The client is created only
when a run is actually written, and tests pass a fake client.
"""

import os
from datetime import UTC, datetime

from clipfinder.errors import ClipfinderError
from clipfinder.pipeline import Run


def build_rows(run: Run, *, now: datetime) -> dict[str, list[dict]]:
    """Row payloads for ``transcripts`` and ``candidates``.

    Scores live on the candidate rows. ``rank`` is null when the window was
    not selected. Column names match ``sql/schema.sql``.
    """
    stamp = now.astimezone(UTC).isoformat()
    selected = {_span(item): rank for rank, item in enumerate(run.selected, start=1)}
    source = run.result.source
    transcripts = [
        {
            "run_id": run.run_id,
            "source": source.input,
            "title": run.transcript.title,
            "video_id": run.transcript.video_id,
            "transcript_source": run.transcript.transcript_source,
            "language": run.transcript.language,
            "segment_index": index,
            "text": segment.text,
            "start_seconds": round(segment.start, 3),
            "end_seconds": round(segment.end, 3),
            "ingested_at": stamp,
        }
        for index, segment in enumerate(run.transcript.segments)
    ]
    candidates = []
    for index, item in enumerate(run.scored):
        rank = selected.get(_span(item))
        breakdown = item.breakdown
        candidates.append(
            {
                "run_id": run.run_id,
                "candidate_index": index,
                "start_seconds": round(item.candidate.start, 3),
                "end_seconds": round(item.candidate.end, 3),
                "duration_seconds": round(item.candidate.duration, 3),
                "text": item.candidate.text,
                "selected": rank is not None,
                "rank": rank,
                "score": item.score,
                "hook": breakdown["hook"],
                "self_contained": breakdown["self_contained"],
                "payoff": breakdown["payoff"],
                "emotion": breakdown["emotion"],
                "quotability": breakdown["quotability"],
                "title": item.title,
                "reason": item.reason,
                "scorer": item.scorer,
                "created_at": stamp,
            }
        )
    return {"transcripts": transcripts, "candidates": candidates}


def write_run(
    run: Run,
    *,
    project: str,
    dataset: str,
    client,
    enabled: bool = True,
    now: datetime | None = None,
) -> dict[str, list[dict]] | None:
    """Insert rows. Returns the payloads, or ``None`` when export is off."""
    if not enabled:
        return None
    if not project or not dataset:
        raise ClipfinderError("BigQuery export needs a project and a dataset.")
    moment = now or datetime.now(UTC)
    rows = build_rows(run, now=moment)
    problems: list[str] = []
    for table, table_rows in rows.items():
        if not table_rows:
            continue
        table_id = f"{project}.{dataset}.{table}"
        errors = client.insert_rows_json(table_id, table_rows)
        if errors:
            problems.append(f"{table_id}: {_summarize(errors)}")
    if problems:
        raise ClipfinderError(
            "BigQuery insert failed. Create the tables from sql/schema.sql. " + " ".join(problems)
        )
    return rows


def client_from_env():
    """Build a BigQuery client. Imported lazily so the extra stays optional."""
    project = os.environ.get("CLIPFINDER_BQ_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        raise ClipfinderError("BigQuery export needs CLIPFINDER_BQ_PROJECT or GOOGLE_CLOUD_PROJECT.")
    try:
        from google.cloud import bigquery
    except ImportError as exc:
        raise ClipfinderError("BigQuery export needs the bq extra: pip install 'clipfinder[bq]'") from exc
    return bigquery.Client(project=project), project


def dataset_from_env() -> str:
    return os.environ.get("CLIPFINDER_BQ_DATASET", "clipfinder")


def _span(item) -> tuple[float, float]:
    return (round(item.candidate.start, 3), round(item.candidate.end, 3))


def _summarize(errors: object) -> str:
    if isinstance(errors, list) and errors:
        first = errors[0]
        if isinstance(first, dict):
            detail = first.get("errors") or first.get("message") or first
            return " ".join(str(detail).split())[:200]
    return "insert rejected"
