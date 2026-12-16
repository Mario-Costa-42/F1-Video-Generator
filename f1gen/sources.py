"""Curated list of approved gameplay videos (sources.txt).

One video per line:

    URL  [START-END ...]  [| caption]  [# comment]

- START-END are the time windows the clip may be taken from (e.g. to skip
  menus, replays or parts with a facecam). Formats: 90, 1:30, 1:02:30.
  Without windows the whole video is allowed (minus intro/outro).
- Text after "|" is the default caption for clips from this video.
- Lines starting with "#" and blank lines are ignored.

Example:

    https://www.youtube.com/watch?v=abc123  2:10-5:30 8:00-9:15  | Suzuka, 1997  # sem facecam
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from pathlib import Path

RANGE_RE = re.compile(r"^(\d+(?::\d{1,2}){0,2}(?:\.\d+)?)-(\d+(?::\d{1,2}){0,2}(?:\.\d+)?)$")


@dataclass
class Entry:
    url: str
    windows: list[tuple[float, float]] = field(default_factory=list)
    caption: str | None = None
    line_no: int = 0


def parse_time(text: str) -> float:
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def format_time(seconds: float) -> str:
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_windows(tokens: list[str], where: str = "") -> list[tuple[float, float]]:
    windows = []
    for tok in tokens:
        m = RANGE_RE.match(tok)
        if not m:
            raise ValueError(f"{where}invalid time window {tok!r} (expected START-END, e.g. 1:30-4:00)")
        start, end = parse_time(m.group(1)), parse_time(m.group(2))
        if end <= start:
            raise ValueError(f"{where}time window {tok!r} ends before it starts")
        windows.append((start, end))
    return windows


def parse_line(line: str, line_no: int = 0) -> Entry | None:
    # Strip comments: a "#" at line start or preceded by whitespace (URLs may contain "#").
    line = re.split(r"(?:^|\s)#", line, maxsplit=1)[0].strip()
    if not line:
        return None
    caption = None
    if "|" in line:
        line, caption = (s.strip() for s in line.split("|", 1))
        caption = caption or None
    url, *rest = line.split()
    where = f"sources line {line_no}: " if line_no else ""
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"{where}expected a URL, got {url!r}")
    return Entry(url=url, windows=parse_windows(rest, where), caption=caption, line_no=line_no)


def load(path: Path) -> list[Entry]:
    if not path.exists():
        return []
    entries = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        entry = parse_line(line, i)
        if entry:
            entries.append(entry)
    return entries


def pick_start(entry: Entry, duration: float, length: float) -> float:
    """Random start inside one of the entry's windows that fits a `length`-second clip."""
    if not entry.windows:
        from .youtube import random_start
        return random_start(duration, length)
    windows = [(s, min(e, duration)) for s, e in entry.windows if min(e, duration) - s >= length]
    if not windows:
        raise ValueError(f"{entry.url}: no time window is at least {length:.0f}s long")
    # Longer windows are proportionally more likely to be picked.
    start, end = random.choices(windows, weights=[e - s for s, e in windows])[0]
    return random.uniform(start, end - length)


def format_entry(url: str, windows: list[tuple[float, float]], caption: str | None,
                 comment: str | None) -> str:
    parts = [url, *(f"{format_time(s)}-{format_time(e)}" for s, e in windows)]
    line = "  ".join(parts)
    if caption:
        line += f"  | {caption}"
    if comment:
        line += f"  # {comment}"
    return line


def append(path: Path, line: str) -> None:
    text = path.read_text(encoding="utf-8") if path.exists() else HEADER
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + line + "\n", encoding="utf-8")


HEADER = """\
# Approved gameplay sources — one video per line:
#   URL  [START-END ...]  [| caption]  [# comment]
# Windows (e.g. 2:10-5:30) limit where clips are taken from; caption is optional.
# Add entries with:  python -m f1gen --add-source URL --windows "2:10-5:30" --caption "Suzuka, 1997"

"""
