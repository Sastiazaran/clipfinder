"""Fetch an existing YouTube caption track.

``youtube-transcript-api`` is tried first. If YouTube blocks that client, the
same captions are requested through yt-dlp's json3 subtitles. Neither path
downloads the video.
"""

import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx

from clipfinder.errors import ClipfinderError
from clipfinder.json3 import parse_json3
from clipfinder.text import make_transcript, segment_from_text
from clipfinder.types import Segment, Transcript

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YOUTUBE_HOSTS = {"youtu.be", "youtube.com", "m.youtube.com", "music.youtube.com"}


def parse_video_id(value: str) -> str:
    raw = value.strip()
    if _VIDEO_ID.fullmatch(raw):
        return raw
    parsed = urlparse(raw)
    host = parsed.netloc.lower().removeprefix("www.")
    if host == "youtu.be":
        candidate = parsed.path.strip("/").split("/")[0]
    elif host in _YOUTUBE_HOSTS:
        query = parse_qs(parsed.query)
        if "v" in query and query["v"]:
            candidate = query["v"][0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live", "v"}:
                candidate = parts[1]
            else:
                candidate = ""
    else:
        candidate = ""
    if _VIDEO_ID.fullmatch(candidate):
        return candidate
    raise ClipfinderError(f"Not a YouTube URL: {value}")


def language_list(language: str) -> list[str]:
    """Priority list for captions. A non-English request still tries English."""
    lang = (language or "en").strip()
    if lang in {"", "auto"}:
        return ["en"]
    if lang == "en" or "-" in lang:
        return [lang]
    return [lang, "en"]


def load_youtube(value: str, languages: list[str]) -> Transcript:
    if value.strip().lower().startswith("file:"):
        raise ClipfinderError("Local files are a CLI feature. Pass a YouTube URL here.")
    video_id = parse_video_id(value)
    try:
        segments, language = fetch_transcript_api(video_id, languages)
        backend = "youtube-transcript-api"
        title = fetch_oembed_title(video_id) or f"YouTube {video_id}"
    except Exception as api_error:
        try:
            segments, language, ytdlp_title = fetch_ytdlp(video_id, languages)
        except Exception as ytdlp_error:
            raise ClipfinderError(
                f"Could not read YouTube captions for {video_id}. "
                f"youtube-transcript-api: {_short(api_error)}. "
                f"yt-dlp: {_short(ytdlp_error)}. "
                "Download the media and pass the file to transcribe it locally."
            ) from ytdlp_error
        backend = "yt-dlp"
        title = ytdlp_title or f"YouTube {video_id}"
    return make_transcript(
        title=title,
        transcript_source="youtube_captions",
        language=language,
        segments=segments,
        video_id=video_id,
        caption_backend=backend,
    )


def fetch_transcript_api(video_id: str, languages: list[str]) -> tuple[list[Segment], str | None]:
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    if hasattr(api, "fetch"):
        fetched = api.fetch(video_id, languages=languages)
    else:  # pragma: no cover - older library
        fetched = YouTubeTranscriptApi.get_transcript(video_id, languages=languages)
    language = getattr(fetched, "language_code", None)
    raw = fetched.to_raw_data() if hasattr(fetched, "to_raw_data") else list(fetched)
    segments: list[Segment] = []
    for snippet in raw:
        if isinstance(snippet, dict):
            text = str(snippet.get("text") or "")
            start = float(snippet["start"])
            duration = float(snippet.get("duration") or 0)
        else:
            text = str(snippet.text)
            start = float(snippet.start)
            duration = float(snippet.duration)
        segment = segment_from_text(text, start, start + duration)
        if segment.text:
            segments.append(segment)
    if not segments:
        raise ClipfinderError("YouTube returned an empty caption track.")
    return segments, language


def fetch_ytdlp(video_id: str, languages: list[str]) -> tuple[list[Segment], str | None, str | None]:
    import json

    import yt_dlp

    langs: list[str] = []
    for language in languages:
        langs.append(language)
        if ".*" not in language:
            langs.append(f"{language}.*")
    url = f"https://www.youtube.com/watch?v={video_id}"
    with tempfile.TemporaryDirectory(prefix="clipfinder-") as tmp:
        options = {
            "skip_download": True,
            "writesubtitles": True,
            "writeautomaticsub": True,
            "subtitleslangs": langs,
            "subtitlesformat": "json3",
            "outtmpl": str(Path(tmp) / video_id),
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "logger": _SilentLogger(),
        }
        with yt_dlp.YoutubeDL(options) as downloader:
            info = downloader.extract_info(url, download=True)
        files = list(Path(tmp).glob("*.json3"))
        if not files:
            raise ClipfinderError("yt-dlp saved no json3 captions.")
        files.sort(key=lambda path: _language_rank(path.name, languages))
        payload = json.loads(files[0].read_text(encoding="utf-8"))
        segments = parse_json3(payload)
        if not segments:
            raise ClipfinderError("yt-dlp captions were empty.")
        title = None
        if isinstance(info, dict):
            raw_title = info.get("title")
            if isinstance(raw_title, str) and raw_title.strip():
                title = raw_title.strip()
        language = _language_from_name(files[0].name)
        return segments, language, title


def fetch_oembed_title(video_id: str) -> str | None:
    """Best-effort video title. A failure here does not fail the transcript."""
    try:
        response = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"},
            timeout=10.0,
        )
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    try:
        title = response.json().get("title")
    except ValueError:
        return None
    if isinstance(title, str) and title.strip():
        return title.strip()
    return None


def _language_rank(filename: str, languages: list[str]) -> tuple[int, str]:
    lowered = filename.lower()
    for index, language in enumerate(languages):
        if f".{language}." in lowered or f".{language}-" in lowered:
            return (index, lowered)
    return (len(languages), lowered)


def _language_from_name(filename: str) -> str | None:
    parts = filename.split(".")
    if len(parts) >= 3:
        return parts[-2]
    return None


def _short(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    if not text:
        return exc.__class__.__name__
    return text[:300]


class _SilentLogger:
    def debug(self, message: str) -> None:
        return None

    def info(self, message: str) -> None:
        return None

    def warning(self, message: str) -> None:
        return None

    def error(self, message: str) -> None:
        return None
