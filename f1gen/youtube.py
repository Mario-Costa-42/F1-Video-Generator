"""Search YouTube for F1 gameplay and download a single segment of it."""

from __future__ import annotations

import random
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import yt_dlp
from yt_dlp.utils import download_range_func

# YouTube's "Creative Commons" search filter.
CC_FILTER = "EgIwAQ%3D%3D"

# YouTube requires solving a JS challenge to list formats; yt-dlp does it with
# deno/node plus its official "ejs" solver script (fetched from yt-dlp's GitHub).
BASE_OPTS = {
    "quiet": True,
    "no_warnings": True,
    "js_runtimes": {"deno": {}, "node": {}},
    "remote_components": ["ejs:github"],
}


@dataclass
class Source:
    url: str
    title: str
    channel: str
    license: str | None
    duration: float


def search(query: str, max_results: int = 25, creative_commons: bool = True,
           min_duration: int = 120, max_duration: int = 3600) -> list[Source]:
    """Return candidate videos for `query`, filtered by license and duration."""
    if creative_commons:
        search_url = ("https://www.youtube.com/results?search_query="
                      + urllib.parse.quote_plus(query) + "&sp=" + CC_FILTER)
    else:
        search_url = f"ytsearch{max_results}:{query}"

    flat_opts = {**BASE_OPTS, "extract_flat": True, "playlistend": max_results}
    with yt_dlp.YoutubeDL(flat_opts) as ydl:
        result = ydl.extract_info(search_url, download=False)

    sources = []
    for entry in (result or {}).get("entries", [])[:max_results]:
        duration = entry.get("duration") or 0
        if not (min_duration <= duration <= max_duration):
            continue
        url = entry.get("url") or f"https://www.youtube.com/watch?v={entry['id']}"
        sources.append(Source(url=url, title=entry.get("title", ""),
                              channel=entry.get("channel") or entry.get("uploader") or "",
                              license=None, duration=duration))
    return sources


def fetch_details(source: Source) -> Source:
    """Fill in the license field (not present in flat search results)."""
    with yt_dlp.YoutubeDL(BASE_OPTS) as ydl:
        info = ydl.extract_info(source.url, download=False)
    source.license = info.get("license")
    source.title = info.get("title", source.title)
    source.channel = info.get("channel") or info.get("uploader") or source.channel
    source.duration = info.get("duration") or source.duration
    return source


def pick_source(query: str, creative_commons: bool = True) -> Source:
    candidates = search(query, creative_commons=creative_commons)
    random.shuffle(candidates)
    for cand in candidates:
        cand = fetch_details(cand)
        if not creative_commons or (cand.license and "creative commons" in cand.license.lower()):
            return cand
    raise RuntimeError(f"No suitable video found for query {query!r}"
                       + (" with a Creative Commons license" if creative_commons else ""))


def download_segment(source: Source, start: float, length: float, out_dir: Path,
                     with_audio: bool = False) -> Path:
    """Download only [start, start+length] of the video, at most 1080p."""
    out_dir.mkdir(parents=True, exist_ok=True)
    fmt = ("bestvideo[height<=1080][vcodec^=avc1]+bestaudio/best[height<=1080]" if with_audio
           else "bestvideo[height<=1080][vcodec^=avc1]/bestvideo[height<=1080]")
    opts = {
        **BASE_OPTS,
        "format": fmt,
        "outtmpl": str(out_dir / "%(id)s_%(section_start)d.%(ext)s"),
        "download_ranges": download_range_func(None, [(start, start + length)]),
        "force_keyframes_at_cuts": True,
        "merge_output_format": "mp4",
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(source.url, download=True)
        requested = info.get("requested_downloads") or [info]
        return Path(requested[0]["filepath"])


def random_start(duration: float, length: float, margin: float = 0.1) -> float:
    """Random start point that skips intros/outros (first/last `margin` of the video)."""
    lo = duration * margin
    hi = max(lo, duration * (1 - margin) - length)
    return random.uniform(lo, hi)
