"""Write the bot contract (JSON) and the human summary (Markdown)."""

import json
from pathlib import Path

from clipfinder.models import ClipfinderResult, dump_result
from clipfinder.timestamps import format_timestamp


def write_outputs(result: ClipfinderResult, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "clips.json"
    markdown_path = directory / "clips.md"
    payload = dump_result(result)
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(result), encoding="utf-8")
    return json_path, markdown_path


def render_markdown(result: ClipfinderResult) -> str:
    source = result.source
    params = result.params
    lines = [
        "# Clipfinder",
        "",
        f"**{source.title}**",
        "",
        f"- Input: `{source.input}`",
        f"- Transcript: {source.transcript_source}",
        f"- Scorer: {params.scorer}" + (f" (`{params.model_name}`)" if params.model_name else ""),
        f"- Runtime: {format_timestamp(source.duration_seconds)}",
        (
            f"- Clips: {result.stats.selected_count} selected from "
            f"{result.stats.candidate_count} windows "
            f"({result.stats.sentence_count} sentences)"
        ),
        "",
    ]
    if params.notes:
        lines.append("Notes:")
        lines.append("")
        for note in params.notes:
            lines.append(f"- {note}")
        lines.append("")
    if not result.clips:
        lines.append("No clip fit the requested duration.")
        lines.append("")
    for clip in result.clips:
        lines.extend(_clip_section(clip))
    lines.append("---")
    lines.append("")
    lines.append(f"Schema {result.schema_version} · run `{result.run_id}`")
    lines.append("")
    return "\n".join(lines)


def _clip_section(clip) -> list[str]:
    scores = clip.score_breakdown
    lines = [
        f"## {clip.rank}. {clip.title}",
        "",
        (f"`{clip.start}`–`{clip.end}` · {clip.duration_seconds:.1f}s · score {clip.score:.3f}"),
        "",
        clip.reason,
        "",
        "| Dimension | Score |",
        "| --- | --- |",
        f"| Hook | {scores.hook:.3f} |",
        f"| Self-contained | {scores.self_contained:.3f} |",
        f"| Payoff | {scores.payoff:.3f} |",
        f"| Emotion | {scores.emotion:.3f} |",
        f"| Quotability | {scores.quotability:.3f} |",
        "",
        "> " + clip.excerpt.replace("\n", "\n> "),
        "",
    ]
    if clip.youtube_url:
        lines.append(f"[Open at this timestamp]({clip.youtube_url})")
        lines.append("")
    if clip.ffmpeg_command:
        lines.append("```bash")
        lines.append(clip.ffmpeg_command)
        lines.append("```")
        lines.append("")
    return lines
