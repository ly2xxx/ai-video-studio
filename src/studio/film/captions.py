"""The narration as WebVTT captions, which every browser can show."""

from collections.abc import Iterable
from html import escape


def make_captions(lines: Iterable[tuple[str, float]]) -> str:
    """One caption for each scene, given its narration and how many seconds it lasts."""
    captions, start = ["WEBVTT\n"], 0.0
    for narration, seconds in lines:
        text = escape(" ".join(narration.split()), quote=False)  # an empty line would end the caption
        captions.append(f"{_clock(start)} --> {_clock(start + seconds)}\n{text}\n")
        start += seconds
    return "\n".join(captions)


def _clock(seconds: float) -> str:
    whole, thousandths = divmod(round(seconds * 1000), 1000)
    return f"{whole // 3600:02}:{whole // 60 % 60:02}:{whole % 60:02}.{thousandths:03}"
