"""
process_video.py
================

End-to-end Skill 1 driver. Given a video file, produces:

    <out>/frames/frame_XXXXXXXX.jpg           (intermediate, 2 fps by default)
    <out>/windows/win_XXXXXX.png              (composite tile image per window)
    <out>/windows/win_XXXXXX.json             (sidecar with per-tile timestamps)
    <out>/windows/manifest.jsonl              (one row per window, machine-readable index)

Defaults match SKILL.md:
    --fps 2          sample rate for frame extraction
    --window-s 90    seconds per window
    --hop-s 30       seconds between window starts (67% overlap)
    --tile-w 96 --tile-h 54    per-frame tile size
    --grid-cols 18 --grid-rows 10    180 frames per 90 s window

Usage
-----
    python process_video.py --in my_video.mp4 --out ./dvw-out
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import List

# Make sibling scripts importable.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_frames import extract as extract_frames, ffprobe_duration_s  # noqa: E402
from build_windows import plan_windows, list_frames  # noqa: E402
from tile_window import render_window  # noqa: E402


def process(
    video_path: Path,
    out_root: Path,
    fps: float,
    window_s: float,
    hop_s: float,
    tile_w: int,
    tile_h: int,
    grid_cols: int,
    grid_rows: int,
    keep_frames: bool,
) -> None:
    out_root.mkdir(parents=True, exist_ok=True)
    frames_dir = out_root / "frames"
    windows_dir = out_root / "windows"
    windows_dir.mkdir(parents=True, exist_ok=True)

    # --- 1. Extract frames ---
    extract_meta = extract_frames(video_path, frames_dir, fps=fps)
    frames = list_frames(frames_dir)
    n_frames = len(frames)
    if n_frames == 0:
        raise SystemExit(f"No frames extracted from {video_path}")

    # --- 2. Plan overlapping windows ---
    plan = plan_windows(n_frames, fps=fps, window_s=window_s, hop_s=hop_s)
    if not plan:
        raise SystemExit("Empty window plan; video may be shorter than 1/fps seconds.")

    capacity = grid_cols * grid_rows
    expected_per_window = int(round(window_s * fps))
    if expected_per_window > capacity:
        raise SystemExit(
            f"Grid capacity {capacity} ({grid_cols}x{grid_rows}) is less than "
            f"window_s*fps={expected_per_window}. Increase grid size or shorten window."
        )

    # --- 3. Render each window + write manifest ---
    manifest_path = windows_dir / "manifest.jsonl"
    with manifest_path.open("w", encoding="utf-8") as mf:
        for w in plan:
            slice_frames = frames[w.start_frame : w.end_frame]
            out_png = windows_dir / f"win_{w.window_index:06d}.png"
            meta = render_window(
                slice_frames,
                out_png,
                start_s=w.start_s,
                fps=fps,
                tile_w=tile_w,
                tile_h=tile_h,
                grid_cols=grid_cols,
                grid_rows=grid_rows,
                window_index=w.window_index,
                source_video=str(video_path),
                write_sidecar=True,
            )
            row = {
                "window_id": f"win_{w.window_index:06d}",
                "window_png": f"windows/{out_png.name}",
                "sidecar": f"windows/{out_png.with_suffix('.json').name}",
                "source_video": str(video_path),
                "hop_s": hop_s,
                **{k: v for k, v in meta.items() if k != "frame_timestamps_s"},
            }
            mf.write(json.dumps(row) + "\n")
            print(f"[render] {out_png.name}  {w.start_s:7.2f}s -> {w.end_s:7.2f}s  ({w.n_frames} frames)")

    # --- 4. Clean up frame cache if requested ---
    if not keep_frames:
        shutil.rmtree(frames_dir, ignore_errors=True)

    duration_s = extract_meta.get("duration_s") or ffprobe_duration_s(video_path)
    print(
        f"\n[done] {len(plan)} windows -> {windows_dir}\n"
        f"        manifest: {manifest_path}\n"
        f"        video duration: {duration_s}s\n"
        f"        frame cache: {'kept at ' + str(frames_dir) if keep_frames else 'deleted'}"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--in", dest="in_path", required=True, help="input video file")
    ap.add_argument("--out", dest="out_root", required=True, help="output directory")
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--window-s", type=float, default=90.0)
    ap.add_argument("--hop-s", type=float, default=30.0)
    ap.add_argument("--tile-w", type=int, default=96)
    ap.add_argument("--tile-h", type=int, default=54)
    ap.add_argument("--grid-cols", type=int, default=18)
    ap.add_argument("--grid-rows", type=int, default=10)
    ap.add_argument(
        "--keep-frames",
        action="store_true",
        help="keep the intermediate frames/ directory (default: delete it after tiling)",
    )
    args = ap.parse_args()

    process(
        video_path=Path(args.in_path).expanduser(),
        out_root=Path(args.out_root).expanduser(),
        fps=args.fps,
        window_s=args.window_s,
        hop_s=args.hop_s,
        tile_w=args.tile_w,
        tile_h=args.tile_h,
        grid_cols=args.grid_cols,
        grid_rows=args.grid_rows,
        keep_frames=args.keep_frames,
    )


if __name__ == "__main__":
    main()
