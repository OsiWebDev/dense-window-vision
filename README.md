# Skill 1 — Dense Window Vision

Gives Claude direct perceptual access to **video content** by sampling frames at 2 fps, slicing them into 90-second overlapping windows, and tiling each window into a single composite PNG. Each window image is a self-contained glance at 90 s of video.

Part of the four-skill video analysis suite. This is the **visual perception layer** that Skill 4 (Synthesis Engine) composes with Skill 2 (Waveform Audio Vision) and Skill 3 (Spectrogram Layer).

---

## Defaults

| Parameter       | Value      |
| --------------- | ---------- |
| Sample rate     | 2 fps      |
| Window length   | 90 s       |
| Window hop      | 30 s (67% overlap — every moment appears in 3 windows) |
| Tile per frame  | 96 × 54    |
| Grid            | 18 × 10 = 180 tiles |
| Composite PNG   | 1728 × 540 |

All overridable via CLI flags (`--fps`, `--window-s`, `--hop-s`, `--tile-w`, `--tile-h`, `--grid-cols`, `--grid-rows`).

---

## Install

```bash
cd skills/dense-window-vision
pip install -r requirements.txt
# ffmpeg binary must also be on PATH
sudo apt install ffmpeg       # WSL / Ubuntu
# or: winget install ffmpeg    # Windows
```

## Verify (no ffmpeg needed, uses synthetic frames)

```bash
python tests/test_windows.py
```

## Process a video end-to-end

```bash
python scripts/process_video.py --in my_video.mp4 --out ./dvw-out
```

Produces:

```
dvw-out/
└── windows/
    ├── win_000000.png      (1728 × 540 composite of frames 0..179)
    ├── win_000000.json     (sidecar: per-tile timestamps)
    ├── win_000001.png      (covers 30s..120s)
    ├── ...
    └── manifest.jsonl      (one row per window)
```

For a 5-minute video: 10 windows. For 1 hour: 120 windows.

## Look up a specific moment

Given a target timestamp `t` in seconds:

1. Find rows in `manifest.jsonl` where `start_s ≤ t ≤ end_s`.
2. Compute tile index `i = round((t - start_s) * fps_sampled)` → `(row=i//grid_cols, col=i%grid_cols)`.
3. Open the window PNG and look at tile `(row, col)`. The exact timestamp is in `frame_timestamps_s[i]` in the sidecar.

## Integration

- **Skill 4 (Synthesis Engine)** consumes `manifest.jsonl` and aligns it with Skill 2's `manifest.jsonl` + Skill 3's spectrogram timestamps on a single global time axis.
- The 30 s hop is chosen so every 1 s of video appears in exactly **3 windows**, giving Claude multiple vantage points on any moment.

## Troubleshooting

| Symptom                              | Cause / fix                                                        |
| ------------------------------------ | ------------------------------------------------------------------ |
| `ffmpeg binary not found on PATH`    | Install ffmpeg (see above). In WSL: `sudo apt install ffmpeg`.     |
| `No frames extracted`                | Video format unreadable by ffmpeg, or codec missing.               |
| Composite looks blurry               | Increase `--tile-w / --tile-h`. 320 × 180 gives HD-ish detail.     |
| Too many windows on long videos      | Increase `--hop-s` (e.g. 45 s = 50% overlap, 90 s = no overlap).   |
| Frame cache fills disk on long videos| Leave `--keep-frames` off (default); cache is deleted after tiling. |
