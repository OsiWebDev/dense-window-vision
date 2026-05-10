"""
tile_window.py
==============

Given a list of frame image paths, resize each to a fixed tile size and
tile them row-major into a single composite PNG. Writes a sidecar JSON
with the per-tile timestamps so the composite is self-describing.

Usage (as a module — called by process_video.py)
------------------------------------------------
    from tile_window import render_window
    render_window(frame_paths, out_png, start_s=90.0, fps=2.0, ...)

Usage (as a script)
-------------------
    python tile_window.py --frames-dir frames/ --start 180 --count 180 \
        --start-s 90.0 --fps 2.0 --out win_003.png
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import List, Optional

from PIL import Image


DEFAULT_TILE_W = 96
DEFAULT_TILE_H = 54
DEFAULT_GRID_COLS = 18
DEFAULT_GRID_ROWS = 10


def render_window(
    frame_paths: List[Path],
    out_png: Path,
    start_s: float,
    fps: float,
    tile_w: int = DEFAULT_TILE_W,
    tile_h: int = DEFAULT_TILE_H,
    grid_cols: int = DEFAULT_GRID_COLS,
    grid_rows: int = DEFAULT_GRID_ROWS,
    window_index: Optional[int] = None,
    source_video: Optional[str] = None,
    write_sidecar: bool = True,
    resample: int = Image.BILINEAR,
) -> dict:
    """Tile `frame_paths` into one composite PNG at `out_png`.

    If len(frame_paths) is less than grid_cols*grid_rows the remaining cells
    are filled with solid black so the layout is always stable.
    """
    capacity = grid_cols * grid_rows
    if len(frame_paths) > capacity:
        raise ValueError(
            f"Received {len(frame_paths)} frames but grid capacity is {capacity}. "
            f"Increase grid_cols/rows or shorten the window."
        )

    composite_w = grid_cols * tile_w
    composite_h = grid_rows * tile_h
    composite = Image.new("RGB", (composite_w, composite_h), color=(0, 0, 0))

    frame_timestamps: List[float] = []

    for i in range(capacity):
        r, c = divmod(i, grid_cols)
        x = c * tile_w
        y = r * tile_h
        if i < len(frame_paths):
            with Image.open(frame_paths[i]) as im:
                im = im.convert("RGB").resize((tile_w, tile_h), resample=resample)
                composite.paste(im, (x, y))
            # One tile per 1/fps second, in reading order.
            frame_timestamps.append(round(start_s + i / fps, 6))
        else:
            # Pad with a sentinel NaN-like value? Use -1 to signal "no frame".
            frame_timestamps.append(-1.0)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    composite.save(str(out_png), format="PNG", optimize=True)

    meta = {
        "window_png": out_png.name,
        "window_index": window_index,
        "source_video": source_video,
        "start_s": start_s,
        "end_s": round(start_s + len(frame_paths) / fps, 6),
        "fps_sampled": fps,
        "n_frames": len(frame_paths),
        "tile_w": tile_w,
        "tile_h": tile_h,
        "grid_cols": grid_cols,
        "grid_rows": grid_rows,
        "image_width": composite_w,
        "image_height": composite_h,
        "frame_timestamps_s": frame_timestamps,
    }
    if write_sidecar:
        sidecar_path = out_png.with_suffix(".json")
        sidecar_path.write_text(json.dumps(meta, indent=2))
        meta["sidecar"] = sidecar_path.name
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--start", type=int, required=True, help="start frame index (inclusive)")
    ap.add_argument("--count", type=int, required=True, help="number of frames to tile")
    ap.add_argument("--start-s", type=float, required=True)
    ap.add_argument("--fps", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tile-w", type=int, default=DEFAULT_TILE_W)
    ap.add_argument("--tile-h", type=int, default=DEFAULT_TILE_H)
    ap.add_argument("--grid-cols", type=int, default=DEFAULT_GRID_COLS)
    ap.add_argument("--grid-rows", type=int, default=DEFAULT_GRID_ROWS)
    args = ap.parse_args()

    frames_dir = Path(args.frames_dir)
    all_frames = sorted(frames_dir.glob("frame_*.jpg"))
    slice_frames = all_frames[args.start : args.start + args.count]
    if not slice_frames:
        raise SystemExit(
            f"No frames selected from {frames_dir} with start={args.start} count={args.count}"
        )
    meta = render_window(
        slice_frames,
        Path(args.out),
        start_s=args.start_s,
        fps=args.fps,
        tile_w=args.tile_w,
        tile_h=args.tile_h,
        grid_cols=args.grid_cols,
        grid_rows=args.grid_rows,
    )
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
