"""Command line: ``clipfinder <url-or-file> --top 8 --min 30 --max 60 --out ./out``."""

import argparse
import sys
from pathlib import Path

from clipfinder import __version__
from clipfinder.bq import client_from_env, dataset_from_env, write_run
from clipfinder.errors import ClipfinderError
from clipfinder.ingest import load_input, media_path_for
from clipfinder.pipeline import analyze
from clipfinder.render import write_outputs


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    if not args.input:
        print("error: input is required", file=sys.stderr)
        return 2
    try:
        _execute(args)
    except ClipfinderError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


def _execute(args: argparse.Namespace) -> None:
    transcript = load_input(args.input, language=args.language, whisper_model=args.whisper_model)
    run = analyze(
        transcript,
        input_label=args.input,
        top=args.top,
        min_seconds=args.min_seconds,
        max_seconds=args.max_seconds,
        scorer=args.scorer,
        model=args.model,
        include_ffmpeg=not args.no_ffmpeg,
        media_path=media_path_for(args.input),
    )
    if args.bq:
        client, project = client_from_env()
        write_run(run, project=project, dataset=dataset_from_env(), client=client, enabled=True)
    json_path, markdown_path = write_outputs(run.result, Path(args.out))
    if not args.quiet:
        count = len(run.result.clips)
        scorer = run.result.params.scorer
        print(f"Wrote {json_path} and {markdown_path} ({count} clips, scorer={scorer}).")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipfinder",
        description=(
            "Find 30–60s vertical clips in a long video and rank them for Shorts or TikTok. "
            "Writes clips.json and clips.md."
        ),
        epilog=(
            "examples:\n"
            "  clipfinder clipfinder/fixtures/sample_transcript.json --top 8 --out ./out\n"
            "  clipfinder 'https://www.youtube.com/watch?v=VIDEO_ID' --top 8 --min 30 --max 60\n"
            "  clipfinder episode.mp4 --language en --whisper-model small\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("input", nargs="?", help="YouTube URL, media file, or transcript JSON")
    parser.add_argument(
        "--top",
        type=int,
        default=8,
        help="how many non-overlapping clips to keep (default: 8)",
    )
    parser.add_argument(
        "--min",
        dest="min_seconds",
        type=float,
        default=30,
        help="minimum seconds (default: 30)",
    )
    parser.add_argument(
        "--max",
        dest="max_seconds",
        type=float,
        default=60,
        help="maximum seconds (default: 60)",
    )
    parser.add_argument("--out", default="./out", help="output directory (default: ./out)")
    parser.add_argument(
        "--scorer",
        choices=("auto", "heuristic", "grok"),
        default="auto",
        help="auto uses Grok when XAI_API_KEY is set, otherwise the heuristic (default: auto)",
    )
    parser.add_argument("--model", default=None, help="Grok model id (default: XAI_MODEL or grok-4.7)")
    parser.add_argument(
        "--language",
        default="en",
        help="caption or Whisper language, or 'auto' (default: en)",
    )
    parser.add_argument(
        "--whisper-model",
        default="small",
        help="faster-whisper model size (default: small)",
    )
    parser.add_argument("--bq", action="store_true", help="write transcripts and scores to BigQuery")
    parser.add_argument("--no-ffmpeg", action="store_true", help="omit the cut command on each clip")
    parser.add_argument("--quiet", action="store_true", help="do not print the output paths")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    return parser
