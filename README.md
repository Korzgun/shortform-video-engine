# shortform-video-engine

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](./pyproject.toml)
[![Zero Python Deps](https://img.shields.io/badge/Dependencies-0%20pip%20deps-success.svg)](#quickstart)

**[English](./README.md) · [Türkçe](./README.tr.md)**

Deterministic **Voice-First** engine for rendering 9:16 short-form videos (`1080×1920 @ 30fps`) with zero Python third-party dependencies — built on top of `FFmpeg` + `ffprobe`.

Instead of cutting video first and cramming voiceover into fixed slots (which causes clipped words and overlap), **`shortform-video-engine` treats voice duration as the source of truth**:

1. **Probe voice beats (`ffprobe`)** and emit a canonical `timeline.json` with enforced breathing gaps (`>= 0.15s`, fail-closed overlap rejection).
2. **Render visuals in 4K supersampled resolution (`4320px`)** before downscaling to `1080×1920` so FFmpeg `zoompan` motions never shimmer on subpixels.
3. **Mix 3 audio layers** — millisecond-accurate voice beats + sidechain-ducked background music + `-16 LUFS` loudness normalization.
4. **Verify compliance before publishing** — dimensions, `h264`/`aac`, `+faststart`, and `volumedetect` dB bounds.

## Architecture

```mermaid
flowchart LR
    V["Voice Beats (WAV/MP3)"] --> P["timeline.py\nffprobe + zero-overlap lock"]
    A["Visual Scenes (PNG/MP4)"] --> C["compositor.py\n4K 4320px Ken Burns + concat"]
    P -->|timeline.json| C
    B["Background Music"] --> M["3-Layer Audio Mix\ndelay + sidechain duck + -16 LUFS"]
    P --> M
    C --> M
    M --> G["validator.py\nffprobe + volumedetect gate"]
    G --> OUT["1080x1920 H.264/AAC\nYouTube / Reels Ready MP4"]
```

## Quickstart (30 seconds)

Requirements: **Python 3.10+** and **`ffmpeg` / `ffprobe`** on `PATH`.

```bash
git clone https://github.com/Korzgun/shortform-video-engine.git
cd shortform-video-engine

# Generate synthetic scenes + voice tones and render a verified 9:16 sample short:
PYTHONPATH=src python3 examples/demo_short.py
```

Or install as a CLI (`sfve`):

```bash
pip install -e .
sfve demo --out-dir demo_output
sfve verify demo_output/demo_short.mp4
```

## Custom Production Spec (`timeline.json`)

Create a `spec.json`:

```json
{
  "fps": 30,
  "width": 1080,
  "height": 1920,
  "beats": [
    {
      "beat_id": "hook",
      "audio_path": "audio/01_hook.wav",
      "visual_path": "scenes/01_hook.png",
      "motion": "zoom_in",
      "pause_after_s": 0.3
    },
    {
      "beat_id": "payoff",
      "audio_path": "audio/02_payoff.wav",
      "visual_path": "scenes/02_payoff.png",
      "motion": "zoom_out",
      "pause_after_s": 0.5
    }
  ]
}
```

Plan, render, and verify:

```bash
sfve plan --spec spec.json --out timeline.json
sfve render --timeline timeline.json --bgm audio/bgm.mp3 --out final_short.mp4
sfve verify final_short.mp4
```

## Korzgun Open-Source Short-Form Stack

| Layer | Repository | Purpose |
|---|---|---|
| Video Assembly | **[shortform-video-engine](https://github.com/Korzgun/shortform-video-engine)** | Voice-first `timeline.json`, 4K Ken Burns compositor & MP4 export |
| Audio Mixing | **[shortform-audio-kit](https://github.com/Korzgun/shortform-audio-kit)** | 3-layer sidechain mixer + CC0 SFX catalog indexer |
| Quality Gates | **[shortform-video-gates](https://github.com/Korzgun/shortform-video-gates)** | Resolution guards, A/V loudness gates & Reels transcoder |
| Publishing | **[meta-reels-direct](https://github.com/Korzgun/meta-reels-direct)** | Direct local MP4 to Instagram Reels / Trial Reels / FB Graph API |

## License

MIT — [Korzgun](https://github.com/Korzgun) ([X @korzgun_ai](https://x.com/korzgun_ai))
