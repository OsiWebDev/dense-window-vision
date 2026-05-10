"""
extract_frames.py
=================

Invoke ffmpeg to extract frames from a video at a fixed sample rate (default
2 fps) into a directory of JPEGs. Each frame is named `frame_XXXXXXXX.jpg`
where the index is zero-based, and its timestamp in seconds is
`index / fps`.

The extractor is deterministic given a fixed video + ffmpeg version: it uses
`-vf fps=<fps>` (not `-r`) to force a uniform frame grid relative to the
input's start time, and `-start_number 0` so the first frame is index 0.

Usage
-----
    python extract_frames.py --in video.mp4 --out frames/ --fps 2
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional


DEFAULT_FPS = 2.0
DEFAULT_JPEG_QUALITY = 3  # ffmpeg -q:v scale: 2 = best, 31 = worst. 3 is near-lossless.


def ensure_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit(
            "ffmpeg binary not found on PATH. Install ffmpeg (e.g. `sudo apt install ffmpeg` "
            "on WSL/Ubuntu, or `winget install ffmpeg` on Windows) and try again."
        )
    return ffmpeg


def ffprobe_duration_s(video_path: Path) -> Optional[float]:
    """Return the duration in seconds, or None if ffprobe cannot determine it."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(video_path),
            ],
            stderr=subprocess.STDOUT,
        )
        info = json.loads(out)
        return float(info["format"]["duration"])
    except Exception:
        return None


def extract(
    video_path: Path,
    out_dir: Path,
    fps: float = DEFAULT_FPS,
    jpeg_quality: int = DEFAULT_JPEG_QUALITY,
) -> dict:
    """Extract frames at `fps`. Returns metadata about the extraction."""
    ffmpeg = ensure_ffmpeg()
    out_dir.mkdir(parents=True, exist_ok=True)
    # Wipe any stale frames; a partial previous run could otherwise confuse
    # downstream windowing.
    for stale in out_dir.glob("frame_*.jpg"):
        stale.unlink()

    pattern = str(out_dir / "frame_%08d.jpg")
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-y",
        "-i",
        str(video_path),
        "-vf",
        f"fps={fps}",
        "-q:v",
        str(jpeg_quality),
        "-start_number",
        "0",
        pattern,
    ]
    print(f"[ffmpeg] {' '.join(cmd)}", file=sys.stderr)
    subprocess.run(cmd, check=True)

    frames = sorted(out_dir.glob("frame_*.jpg"))
    duration_s = ffprobe_duration_s(video_path)
    meta = {
        "source_video": str(video_path),
        "out_dir": str(out_dir),
        "fps": fps,
        "n_frames": len(frames),
        "duration_s": duration_s,
        "first_frame": frames[0].name if frames else None,
        "last_frame": frames[-1].name if frames else None,
    }
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="in_path", required=True)
    ap.add_argument("--out", dest="out_dir", required=True)
    ap.add_argument("--fps", type=float, default=DEFAULT_FPS)
    ap.add_argument(
        "--jpeg-quality",
        type=int,
        default=DEFAULT_JPEG_QUALITY,
        help="ffmpeg -q:v (2=best, 31=worst). Default 3 (near-lossless).",
    )
    args = ap.parse_args()
    meta = extract(
        Path(args.in_path),
        Path(args.out_dir),
        fps=args.fps,
        jpeg_quality=args.jpeg_quality,
    )
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
