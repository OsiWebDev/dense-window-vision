"""
build_windows.py
================

Given a directory of frames extracted at a fixed fps, compute the set of
overlapping windows. Each window is a contiguous slice of
`window_s * fps` frames; windows advance by `hop_s * fps` frames.

This module does NOT render tiles; it only returns/prints the slice plan.
`tile_window.py` consumes the plan and renders the actual composite PNG.

A window is right-anchored at end-of-video so the last window still contains
a full `window_s * fps` frames if the video is long enough. For shorter
videos a single partial window is emitted.

Usage (as a script — prints the plan as JSON)
---------------------------------------------
    python build_windows.py --frames-dir frames/ --fps 2 --window-s 90 --hop-s 30
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List


DEFAULT_FPS = 2.0
DEFAULT_WINDOW_S = 90.0
DEFAULT_HOP_S = 30.0


@dataclass
class Window:
    window_index: int
    start_frame: int  # inclusive
    end_frame: int    # exclusive
    start_s: float
    end_s: float
    fps: float
    n_frames: int


def list_frames(frames_dir: Path) -> List[Path]:
    return sorted(frames_dir.glob("frame_*.jpg"))


def plan_windows(
    n_frames: int,
    fps: float = DEFAULT_FPS,
    window_s: float = DEFAULT_WINDOW_S,
    hop_s: float = DEFAULT_HOP_S,
) -> List[Window]:
    if n_frames <= 0:
        return []
    if fps <= 0 or window_s <= 0 or hop_s <= 0:
        raise ValueError("fps, window_s, and hop_s must all be positive")

    window_n = max(1, int(round(window_s * fps)))
    hop_n = max(1, int(round(hop_s * fps)))

    windows: List[Window] = []

    # Short video: emit one partial window covering the whole thing.
    if n_frames < window_n:
        windows.append(
            Window(
                window_index=0,
                start_frame=0,
                end_frame=n_frames,
                start_s=0.0,
                end_s=n_frames / fps,
                fps=fps,
                n_frames=n_frames,
            )
        )
        return windows

    idx = 0
    start = 0
    while start + window_n <= n_frames:
        end = start + window_n
        windows.append(
            Window(
                window_index=idx,
                start_frame=start,
                end_frame=end,
                start_s=start / fps,
                end_s=end / fps,
                fps=fps,
                n_frames=window_n,
            )
        )
        idx += 1
        start += hop_n

    # If the last window's end < n_frames, right-anchor one more window
    # so we still get a full-sized window covering the tail of the video.
    last_end = windows[-1].end_frame if windows else 0
    if last_end < n_frames:
        start = n_frames - window_n
        windows.append(
            Window(
                window_index=idx,
                start_frame=start,
                end_frame=n_frames,
                start_s=start / fps,
                end_s=n_frames / fps,
                fps=fps,
                n_frames=window_n,
            )
        )

    return windows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--fps", type=float, default=DEFAULT_FPS)
    ap.add_argument("--window-s", type=float, default=DEFAULT_WINDOW_S)
    ap.add_argument("--hop-s", type=float, default=DEFAULT_HOP_S)
    args = ap.parse_args()

    frames = list_frames(Path(args.frames_dir))
    plan = plan_windows(len(frames), fps=args.fps, window_s=args.window_s, hop_s=args.hop_s)
    print(json.dumps([asdict(w) for w in plan], indent=2))


if __name__ == "__main__":
    main()
