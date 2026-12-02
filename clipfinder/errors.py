"""Errors that are safe to show on a terminal or in the web UI."""


class ClipfinderError(Exception):
    """A problem the caller can fix, with a message that contains no secrets."""
