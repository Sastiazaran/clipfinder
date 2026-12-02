"""Shell commands a bot can run to cut one clip to a 9:16 frame."""

import re
import shlex
from pathlib import Path

VERTICAL_FILTER = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".aac", ".ogg"}


def clip_command(
    *,
    rank: int,
    start: float,
    end: float,
    video_id: str | None,
    media_path: str | None,
) -> str:
    """A command that produces ``clip-NN.mp4`` (or ``.m4a`` for audio).

    YouTube inputs are downloaded with ``yt-dlp --download-sections`` and then
    scaled. Local video is trimmed with ffmpeg. A transcript with no media
    file gets a command that still shows the cut, with the literal input name
    ``INPUT``.
    """
    if video_id and not media_path:
        return _youtube(video_id, start, end, rank)
    if media_path and Path(media_path).suffix.lower() in AUDIO_EXTENSIONS:
        return _audio(media_path, start, end, f"clip-{rank:02d}.m4a")
    source = media_path or "INPUT"
    return _video(source, start, end, f"clip-{rank:02d}.mp4", quote_source=media_path is not None)


def _youtube(video_id: str, start: float, end: float, rank: int) -> str:
    url = f"https://www.youtube.com/watch?v={video_id}"
    section = f"*{start:.3f}-{end:.3f}"
    source = f"clip-{rank:02d}-source.mp4"
    output = f"clip-{rank:02d}.mp4"
    fetch = (
        f"yt-dlp -f {shlex.quote('bv*[height<=1080]+ba/b')} "
        f"--download-sections {shlex.quote(section)} "
        f"-o {shlex.quote(source)} {shlex.quote(url)}"
    )
    scale = (
        f"ffmpeg -y -i {shlex.quote(source)} -vf {_quote(VERTICAL_FILTER)} "
        f"-c:v libx264 -preset veryfast -crf 20 -c:a aac -b:a 160k "
        f"-movflags +faststart {shlex.quote(output)}"
    )
    return f"{fetch} && {scale}"


def _video(source: str, start: float, end: float, output: str, *, quote_source: bool) -> str:
    source_token = shlex.quote(source) if quote_source else source
    return (
        f"ffmpeg -y -ss {start:.3f} -to {end:.3f} -i {source_token} "
        f"-vf {_quote(VERTICAL_FILTER)} -c:v libx264 -preset veryfast -crf 20 "
        f"-c:a aac -b:a 160k -movflags +faststart {shlex.quote(output)}"
    )


def _audio(source: str, start: float, end: float, output: str) -> str:
    return (
        f"ffmpeg -y -ss {start:.3f} -to {end:.3f} -i {shlex.quote(source)} "
        f"-c:a aac -b:a 160k {shlex.quote(output)}"
    )


def _quote(value: str) -> str:
    """Quote for a shell. ``shlex.quote`` leaves commas bare, and ffmpeg filters use them."""
    if re.fullmatch(r"[A-Za-z0-9_./:@%+=-]+", value):
        return value
    return "'" + value.replace("'", "'\"'\"'") + "'"


def youtube_watch_url(video_id: str, start_seconds: float) -> str:
    return f"https://www.youtube.com/watch?v={video_id}&t={int(start_seconds)}s"
