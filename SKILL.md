---
name: dense-window-vision
description: Gives Claude direct perceptual access to video content by sampling frames at 2fps, slicing them into 90-second overlapping windows, and tiling each window into a single composite image. Use whenever the user asks about the visual content, scene composition, motion, or narrative structure of a video file.
version: 0.1.0
author: video-skill-library
---

# Dense Window Vision

This skill lets you (Claude) **see** a video by turning it into a small set of dense composite images — one per 90-second overlapping window — each showing 180 frames sampled at 2fps. Instead of trying to reason about a multi-minute video blindly, you view a handful of window images and perceive motion, scene changes, gesture, and composition directly.

## When to use

- User provides a video file and asks about visual content, actions, scene changes, or what's happening over time.
- User asks "summarise this video" / "describe what I'm watching" / "find the moment where X happens".
- Upstream: Skill 4 (Synthesis Engine) composes Dense Window Vision with Skills 2 and 3 on a unified timestamp axis.

## Directory layout

```
dense-window-vision/
├── SKILL.md                         ← this file
├── requirements.txt                 ← Pillow, numpy (ffmpeg is an external binary)
├── scripts/
│   ├── extract_frames.py            ← ffmpeg → raw frames at 2fps
│   ├── build_windows.py             ← slice 2fps frames into overlapping windows
│   ├── tile_window.py               ← tile 180 frames into a composite grid PNG
│   └── process_video.py             ← end-to-end: video → windows/*.png + manifest.jsonl
└── tests/
    └── test_windows.py              ← synthetic frames → windows → verify timestamps
```

## Window geometry (defaults)

| Parameter       | Value   | Notes                                          |
| --------------- | ------- | ---------------------------------------------- |
| Frame rate      | 2 fps   | 1 frame every 500 ms                           |
| Window length   | 90 s    | 180 frames per window                          |
| Window hop      | 30 s    | 67% overlap — every moment appears in 3 windows |
| Tile per frame  | 96 × 54 | 16:9 mini-thumbnail (2×3 downscale of 288×162) |
| Grid layout     | 18 × 10 | 180 frames laid out left-to-right, top-to-bottom |
| Composite size  | 1728 × 540 | One PNG per window                          |

At the end of a video, the final window is right-anchored so it still contains a full 180 frames when enough video is available; shorter videos produce a single partial window. All defaults are configurable via CLI flags.

## Reading a window image (what you, Claude, should look for)

- **Tiles read left-to-right, top-to-bottom = 500 ms per tile**, 9 seconds per row. Tile `(row r, col c)` corresponds to timestamp `t = window_start + (r*18 + c) * 0.5` seconds.
- **Repeated tiles across a row** = static scene, talking-head, or stillness.
- **Abrupt tile-to-tile colour/composition change** = scene cut or shot change.
- **Gradual drift across many tiles** = camera pan, zoom, or slow motion.
- **Vertical stripes of similar tiles** = periodic events exactly 9 s apart.
- **A near-uniform row followed by chaotic motion** = cut from static shot to action.

## Manifest schema (`<out>/windows/manifest.jsonl`)

One JSON object per window:

```json
{
  "window_id": "win_000003",
  "window_index": 3,
  "window_png": "windows/win_000003.png",
  "sidecar": "windows/win_000003.json",
  "source_video": "input.mp4",
  "start_s": 90.0,
  "end_s": 180.0,
  "hop_s": 30.0,
  "fps_sampled": 2.0,
  "n_frames": 180,
  "tile_w": 96,
  "tile_h": 54,
  "grid_cols": 18,
  "grid_rows": 10,
  "image_width": 1728,
  "image_height": 540,
  "frame_timestamps_s": [90.0, 90.5, 91.0, "..."]
}
```

The `frame_timestamps_s` array has one entry per tile in reading order, so you can ask "what timestamp is that third tile on row 4?" and get an exact answer.

## Typical workflow

1. **Process a video into windows:**
   ```
   python scripts/process_video.py --in clip.mp4 --out ./dvw-out
   ```
   → writes `dvw-out/windows/win_*.png` + `manifest.jsonl`.
2. **View any window image directly** — each PNG is self-contained visual perception of 90 s of video.
3. **Look up a specific moment** — find the window(s) whose `start_s ≤ t ≤ end_s` in `manifest.jsonl`, then compute the tile index `i = round((t - start_s) * 2)` → `(row=i//18, col=i%18)`.

## Design guarantees

- **Uniform time grid:** exactly `fps_sampled` frames per second, rounded to `1/fps_sampled`-second timestamps.
- **Determinism:** identical input video + config → identical output bytes (ffmpeg is a blocker here only if the user's ffmpeg differs across machines).
- **Timestamp exposure:** every tile has a known absolute timestamp in both the sidecar JSON and the manifest.
- **No model weights** required — pure ffmpeg + Pillow.

## Dependencies

- `ffmpeg` binary on PATH (standard on Linux/WSL; on Windows install via winget / chocolatey or use WSL).
- `Pillow`, `numpy` (see `requirements.txt`).
