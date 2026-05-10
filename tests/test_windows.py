"""
test_windows.py
===============

Tests Skill 1's windowing + tiling without requiring ffmpeg or a real video.

    1. Generate N synthetic JPEG frames (coloured gradient, index visible).
    2. Run plan_windows() at 2 fps / 90 s window / 30 s hop.
    3. Assert the plan has the expected count, coverage, and right-anchoring.
    4. Render one window via tile_window.render_window() and check its
       dimensions, frame count, sidecar timestamps, and tile capacity.

Run
---
    python tests/test_windows.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

from build_windows import plan_windows, list_frames  # noqa: E402
from tile_window import render_window  # noqa: E402


def _synth_frames(dir_: Path, n: int, size=(288, 162)) -> None:
    """Write n indexed JPEGs at fps=2 into dir_."""
    dir_.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        # Colour shifts gradually so we can visually verify tile ordering.
        r = (i * 7) % 256
        g = (i * 13) % 256
        b = (i * 17) % 256
        im = Image.new("RGB", size, color=(r, g, b))
        d = ImageDraw.Draw(im)
        d.text((6, 6), str(i), fill=(255, 255, 255))
        im.save(dir_ / f"frame_{i:08d}.jpg", format="JPEG", quality=90)


def test_plan_basic() -> None:
    # 240 s video at 2 fps = 480 frames.
    plan = plan_windows(n_frames=480, fps=2.0, window_s=90.0, hop_s=30.0)
    # Strides of 30 s starting at 0: 0, 30, 60, 90, 120, 150 — the last whose
    # end (90+150=240) fits exactly at n_frames. Expected: 6 windows, all
    # the same length 180. No right-anchor needed since last_end == n_frames.
    assert len(plan) == 6, f"expected 6 windows, got {len(plan)}"
    assert all(w.n_frames == 180 for w in plan), [w.n_frames for w in plan]
    assert plan[0].start_s == 0.0
    assert plan[-1].end_s == 240.0
    print(f"[pass] plan_basic: {len(plan)} windows, start_s=[0, 30, 60, 90, 120, 150]")


def test_plan_right_anchor() -> None:
    # 125 s video at 2 fps = 250 frames. Strides 0, 30, 60. Window at 60 ends
    # at 150 which is too far (only 125 frames => ends before 250). Actually:
    # stride 0 -> end 90 * 2 = 180 frames, ok.
    # stride 30 * 2 = 60 -> end 60 + 180 = 240, ok.
    # stride 60 * 2 = 120 -> end 120 + 180 = 300 > 250, STOP loop.
    # Right-anchor: start = 250 - 180 = 70 frames, i.e. start_s=35, end_s=125.
    plan = plan_windows(n_frames=250, fps=2.0, window_s=90.0, hop_s=30.0)
    assert len(plan) == 3, f"expected 3 (2 strided + 1 right-anchored), got {len(plan)}"
    assert plan[-1].end_frame == 250
    assert plan[-1].n_frames == 180
    print(f"[pass] plan_right_anchor: tail window start_s={plan[-1].start_s} end_s={plan[-1].end_s}")


def test_plan_short_video() -> None:
    # 30 s video at 2 fps = 60 frames < window_n=180 => single partial window.
    plan = plan_windows(n_frames=60, fps=2.0, window_s=90.0, hop_s=30.0)
    assert len(plan) == 1
    assert plan[0].n_frames == 60
    assert plan[0].start_s == 0.0
    assert plan[0].end_s == 30.0
    print(f"[pass] plan_short_video: single partial window of {plan[0].n_frames} frames")


def test_render_window() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames_dir = tmp / "frames"
        _synth_frames(frames_dir, n=180)
        frames = list_frames(frames_dir)
        assert len(frames) == 180

        out_png = tmp / "win_000000.png"
        meta = render_window(
            frames,
            out_png,
            start_s=0.0,
            fps=2.0,
            tile_w=96,
            tile_h=54,
            grid_cols=18,
            grid_rows=10,
            window_index=0,
            source_video="synth",
        )
        assert out_png.exists()
        with Image.open(out_png) as im:
            assert im.size == (1728, 540), im.size
        assert meta["n_frames"] == 180
        assert meta["image_width"] == 1728
        assert meta["image_height"] == 540
        # Timestamps are 0.5 s apart starting at 0.
        ts = meta["frame_timestamps_s"]
        assert len(ts) == 180
        assert ts[0] == 0.0
        assert ts[1] == 0.5
        assert ts[-1] == 89.5

        sidecar = out_png.with_suffix(".json")
        assert sidecar.exists()
        parsed = json.loads(sidecar.read_text())
        assert parsed["frame_timestamps_s"] == ts
        print(f"[pass] render_window: {meta['image_width']}x{meta['image_height']} PNG "
              f"with {meta['n_frames']} tiles, first/last ts={ts[0]}/{ts[-1]}")


def test_render_partial() -> None:
    """A partial window (fewer than grid capacity frames) pads with black."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        frames_dir = tmp / "frames"
        _synth_frames(frames_dir, n=60)
        frames = list_frames(frames_dir)

        out_png = tmp / "win_partial.png"
        meta = render_window(
            frames,
            out_png,
            start_s=0.0,
            fps=2.0,
        )
        assert meta["n_frames"] == 60
        ts = meta["frame_timestamps_s"]
        # First 60 tiles populated, rest sentinel -1.0.
        assert all(ts[i] >= 0.0 for i in range(60))
        assert all(ts[i] == -1.0 for i in range(60, len(ts)))
        print(f"[pass] render_partial: {meta['n_frames']}/{len(ts)} tiles populated")


if __name__ == "__main__":
    test_plan_basic()
    test_plan_right_anchor()
    test_plan_short_video()
    test_render_window()
    test_render_partial()
    print("\nAll dense-window-vision tests passed.")
