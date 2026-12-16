"""Command-line entry point: python -m f1gen [options]."""

from __future__ import annotations

import argparse
import random
import time
from pathlib import Path

from . import render, sources, youtube

DEFAULT_QUERIES = [
    "F1 25 onboard lap", "F1 24 cockpit cam gameplay", "F1 23 onboard rain",
    "F1 game Monaco onboard", "F1 game Suzuka onboard lap", "F1 game Spa onboard",
]


def main() -> None:
    p = argparse.ArgumentParser(description="Generate vintage-style 9:16 F1 game clips.")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--input", type=Path, help="Use a local gameplay file instead of YouTube.")
    src.add_argument("--url", help="Use a specific YouTube video URL.")
    src.add_argument("--query", help="YouTube search query.")
    src.add_argument("--search", action="store_true",
                     help="Search YouTube with a random query even if sources.txt has entries.")
    src.add_argument("--add-source", metavar="URL",
                     help="Check a YouTube video and append it to the sources file, then exit.")
    p.add_argument("--sources", type=Path, default=Path("sources.txt"),
                   help="Approved sources file (default: sources.txt). Used when no "
                        "--input/--url/--query/--search is given.")
    p.add_argument("--windows", help="With --add-source: allowed time windows, "
                                     "e.g. '2:10-5:30, 8:00-9:15'.")
    p.add_argument("--any-license", action="store_true",
                   help="Do not restrict YouTube search to Creative Commons videos.")
    p.add_argument("--music", type=Path, help="Music file (default: random track from --music-dir).")
    p.add_argument("--music-dir", type=Path, default=Path("music"))
    p.add_argument("--length", type=float, default=20, help="Clip length in seconds (default 20).")
    p.add_argument("--start", type=float, help="Start offset in source (default: random).")
    p.add_argument("--framing", choices=["crop", "blur"], default="crop",
                   help="crop = fill 9:16 by center crop; blur = full frame over blurred background.")
    p.add_argument("--game-volume", type=float, default=0.0,
                   help="Mix original game audio at this volume (0 = music only).")
    p.add_argument("--caption", help="Optional text overlay, e.g. 'Monaco, 1995'.")
    p.add_argument("--encoder", choices=["auto", "nvenc", "x264"], default="auto",
                   help="Video encoder (auto = NVENC if available, else x264).")
    p.add_argument("--out", type=Path, help="Output file (default: output/f1_<timestamp>.mp4).")
    p.add_argument("--seed", type=int, help="Random seed for reproducible picks.")
    args = p.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    if args.add_source:
        add_source(args)
        return

    out = args.out or Path("output") / f"f1_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
    music = args.music or render.pick_music(args.music_dir)
    credits = [f"Music: {music.name}"]

    if args.input:
        duration = render.probe_duration(args.input)
        start = args.start if args.start is not None else (
            youtube.random_start(duration, args.length) if duration > args.length else 0)
        clip = _trim_local(args.input, start, args.length)
    else:
        entry = None
        approved = [] if (args.url or args.query or args.search) else sources.load(args.sources)
        if args.url:
            source = youtube.fetch_details(youtube.Source(args.url, "", "", None, 0))
        elif approved:
            entry = random.choice(approved)
            print(f"Approved source ({args.sources}:{entry.line_no})")
            source = youtube.fetch_details(youtube.Source(entry.url, "", "", None, 0))
        else:
            query = args.query or random.choice(DEFAULT_QUERIES)
            print(f"Searching YouTube: {query!r}")
            source = youtube.pick_source(query, creative_commons=not args.any_license)
        print(f"Source: {source.title} — {source.channel}\n        {source.url}\n"
              f"        license: {source.license}")
        if args.start is not None:
            start = args.start
        elif entry:
            start = sources.pick_start(entry, source.duration, args.length)
        else:
            start = youtube.random_start(source.duration, args.length)
        if entry and entry.caption and not args.caption:
            args.caption = entry.caption
        print(f"Downloading {args.length:.0f}s from {start:.0f}s ...")
        clip = youtube.download_segment(source, start, args.length, Path("cache"),
                                        with_audio=args.game_volume > 0)
        credits.insert(0, f"Gameplay: \"{source.title}\" by {source.channel} — {source.url}"
                          f" ({source.license or 'license unknown'})")

    print(f"Music: {music}")
    print(f"Rendering → {out}")
    render.render(clip, music, out, args.length, framing=args.framing,
                  game_volume=args.game_volume, caption=args.caption,
                  encoder=args.encoder)
    out.with_suffix(".credits.txt").write_text("\n".join(credits) + "\n")
    print(f"Done: {out}\nCredits: {out.with_suffix('.credits.txt')}")


def add_source(args: argparse.Namespace) -> None:
    windows = sources.parse_windows(
        [w.replace(" ", "") for w in (args.windows or "").split(",") if w.strip()])
    existing = {e.url for e in sources.load(args.sources)}
    source = youtube.fetch_details(youtube.Source(args.add_source, "", "", None, 0))
    print(f"{source.title} — {source.channel}\n"
          f"duration: {sources.format_time(source.duration)}  license: {source.license}")
    if source.url in existing or args.add_source in existing:
        raise SystemExit(f"Already in {args.sources}.")
    if not (source.license and "creative commons" in source.license.lower()):
        print("WARNING: not Creative Commons — only reuse it if you have the creator's permission.")
    for start, end in windows:
        if end > source.duration:
            print(f"WARNING: window {sources.format_time(start)}-{sources.format_time(end)} "
                  f"goes past the end of the video ({sources.format_time(source.duration)}).")
    line = sources.format_entry(args.add_source, windows, args.caption,
                                f"{source.title} — {source.channel}")
    sources.append(args.sources, line)
    print(f"Added to {args.sources}:\n  {line}")


def _trim_local(path: Path, start: float, length: float) -> Path:
    import subprocess
    tmp = Path("cache") / f"{path.stem}_{int(start)}.mp4"
    tmp.parent.mkdir(exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(start),
                    "-i", str(path), "-t", str(length), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-c:a", "aac", str(tmp)], check=True)
    return tmp


if __name__ == "__main__":
    main()
