from clipfinder.commands import clip_command


def test_local_video_is_a_vertical_ffmpeg_cut() -> None:
    command = clip_command(rank=1, start=1.5, end=31.5, video_id=None, media_path="my video.mp4")
    assert "'my video.mp4'" in command
    assert "-ss 1.500" in command
    assert "-to 31.500" in command
    assert "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" in command
    assert "clip-01.mp4" in command


def test_audio_skips_the_frame_filter() -> None:
    command = clip_command(rank=2, start=0, end=30, video_id=None, media_path="talk.mp3")
    assert "scale=" not in command
    assert "clip-02.m4a" in command


def test_youtube_downloads_the_section_then_scales() -> None:
    command = clip_command(rank=3, start=12, end=48, video_id="dQw4w9WgXcQ", media_path=None)
    assert "yt-dlp" in command
    assert "12.000-48.000" in command
    assert "watch?v=dQw4w9WgXcQ" in command
    assert "clip-03.mp4" in command


def test_transcript_only_uses_an_input_placeholder() -> None:
    command = clip_command(rank=1, start=0, end=30, video_id=None, media_path=None)
    assert "-i INPUT " in command
