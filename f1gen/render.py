"""FFmpeg pipeline: 9:16 framing, vintage look, music mix, fades."""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path

W, H = 1080, 1920
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac"}

# Warm, faded, slightly soft "film/VHS" look.
VINTAGE = ",".join([
    "curves=preset=vintage",
    "eq=saturation=0.8:contrast=1.05:brightness=0.02:gamma=1.05",
    "unsharp=5:5:-0.4",
    "noise=alls=14:allf=t",
    "vignette=angle=PI/4.5",
])


# Grain is expensive to compress; cap the bitrate (platforms re-encode anyway).
ENCODERS = {
    "nvenc": ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "23",
              "-b:v", "12M", "-maxrate", "16M", "-bufsize", "32M", "-profile:v", "high"],
    "x264": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
             "-maxrate", "16M", "-bufsize", "32M", "-profile:v", "high"],
}


def detect_encoder() -> str:
    """Prefer NVENC when an NVIDIA GPU can actually encode; fall back to x264."""
    test = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
         "color=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
        capture_output=True)
    return "nvenc" if test.returncode == 0 else "x264"


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def has_audio(path: Path) -> bool:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return bool(out.strip())


def pick_music(music_dir: Path) -> Path:
    tracks = [p for p in music_dir.rglob("*") if p.suffix.lower() in AUDIO_EXTS]
    if not tracks:
        raise FileNotFoundError(f"No audio files in {music_dir}/ — add some tracks there.")
    return random.choice(tracks)


def framing_filter(mode: str) -> str:
    """Return a filtergraph fragment from [0:v] to [framed]."""
    if mode == "crop":
        return (f"[0:v]crop=w='min(iw,ih*9/16)':h=ih,scale={W}:{H}:flags=lanczos,"
                f"setsar=1[framed]")
    if mode == "blur":
        return (f"[0:v]split[bgsrc][fgsrc];"
                f"[bgsrc]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"gblur=sigma=30,eq=brightness=-0.08[bg];"
                f"[fgsrc]scale={W}:-2:flags=lanczos[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[framed]")
    raise ValueError(f"Unknown framing mode: {mode}")


def render(video: Path, music: Path, out: Path, length: float, framing: str = "crop",
           game_volume: float = 0.0, music_volume: float = 0.9, fade: float = 1.0,
           caption: str | None = None, fps: int = 30, encoder: str = "auto") -> Path:
    if encoder == "auto":
        encoder = detect_encoder()
    length = min(length, probe_duration(video))
    music_len = probe_duration(music)
    music_start = random.uniform(0, max(0.0, music_len - length - 5)) if music_len > length + 10 else 0
    fade_out_at = max(0.0, length - fade)

    vchain = f"[framed]fps={fps},{VINTAGE}"
    if caption:
        safe = caption.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
        vchain += (f",drawtext=text='{safe}':fontcolor=white@0.85:fontsize=54:"
                   f"x=(w-text_w)/2:y=h*0.82:shadowcolor=black@0.6:shadowx=2:shadowy=2")
    vchain += f",fade=t=in:st=0:d={fade},fade=t=out:st={fade_out_at}:d={fade},format=yuv420p[v]"

    achain = (f"[1:a]volume={music_volume},afade=t=in:st=0:d={fade},"
              f"afade=t=out:st={fade_out_at}:d={fade}")
    if game_volume > 0 and has_audio(video):
        achain += (f"[m];[0:a]volume={game_volume}[g];"
                   f"[m][g]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        achain += "[a]"

    filtergraph = ";".join([framing_filter(framing), vchain, achain])
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats", "-filter_complex_threads", "8",
        "-t", f"{length}", "-i", str(video),
        "-ss", f"{music_start}", "-stream_loop", "-1", "-i", str(music),
        "-filter_complex", filtergraph,
        "-map", "[v]", "-map", "[a]", "-t", f"{length}",
        *ENCODERS[encoder],
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        "-movflags", "+faststart",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    return out
