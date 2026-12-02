"""Format and parse ``HH:MM:SS.mmm`` timestamps.

Seconds in the JSON are the same values the clock strings encode, so a bot
can use either field and get the same cut point.
"""

_MS_PER_HOUR = 3_600_000
_MS_PER_MINUTE = 60_000
_MS_PER_SECOND = 1_000


def quantize(seconds: float) -> float:
    """Round to the nearest millisecond."""
    if seconds < 0:
        raise ValueError("timestamp cannot be negative")
    return int(round(seconds * 1000)) / 1000


def format_timestamp(seconds: float) -> str:
    """Format seconds as ``HH:MM:SS.mmm``. Hours may exceed 99."""
    if seconds < 0:
        raise ValueError("timestamp cannot be negative")
    total_ms = int(round(seconds * 1000))
    hours, remainder = divmod(total_ms, _MS_PER_HOUR)
    minutes, remainder = divmod(remainder, _MS_PER_MINUTE)
    secs, millis = divmod(remainder, _MS_PER_SECOND)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def parse_timestamp(value: str) -> float:
    """Parse ``HH:MM:SS.mmm`` back to seconds."""
    try:
        hours_text, minutes_text, rest = value.split(":")
        seconds_text, millis_text = rest.split(".")
        if len(millis_text) != 3:
            raise ValueError
        hours = int(hours_text)
        minutes = int(minutes_text)
        secs = int(seconds_text)
        millis = int(millis_text)
    except ValueError as exc:
        raise ValueError(f"not a timestamp: {value}") from exc
    if hours < 0 or not 0 <= minutes < 60 or not 0 <= secs < 60:
        raise ValueError(f"not a timestamp: {value}")
    return hours * 3600 + minutes * 60 + secs + millis / 1000
