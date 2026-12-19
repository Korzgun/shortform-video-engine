"""Pre-publish video/audio compliance verification using ffprobe and volumedetect."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

_MEAN_VOL_RE = re.compile(r"mean_volume:\s*([-\d.]+)\s*dB")
_MAX_VOL_RE = re.compile(r"max_volume:\s*([-\d.]+)\s*dB")


def verify_video(
    video_path: str | Path,
    *,
    expected_width: int = 1080,
    expected_height: int = 1920,
    min_mean_db: float = -30.0,
    max_peak_db: float = -0.3,
    ffprobe_bin: str = "ffprobe",
    ffmpeg_bin: str = "ffmpeg",
) -> dict[str, Any]:
    """Inspect rendered MP4 streams and audio loudness; raise ValueError on compliance failures."""
    path = Path(video_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise FileNotFoundError(f"Missing or empty video: {path}")

    probe = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size:stream=codec_type,codec_name,width,height,pix_fmt,sample_rate,channels",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    info = json.loads(probe.stdout)
    streams = info.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v_stream or not a_stream:
        raise ValueError(f"Video and audio streams required in {path}; found {[s.get('codec_type') for s in streams]}")

    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    if width != expected_width or height != expected_height:
        raise ValueError(f"Resolution mismatch {width}x{height} != {expected_width}x{expected_height}")
    if v_stream.get("codec_name") != "h264":
        raise ValueError(f"Expected h264 video codec, got {v_stream.get('codec_name')}")
    if a_stream.get("codec_name") != "aac":
        raise ValueError(f"Expected aac audio codec, got {a_stream.get('codec_name')}")

    vol = subprocess.run(
        [ffmpeg_bin, "-v", "info", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    m_mean = _MEAN_VOL_RE.search(vol.stderr)
    m_max = _MAX_VOL_RE.search(vol.stderr)
    if not m_mean or not m_max:
        raise RuntimeError(f"volumedetect output missing dB stats for {path}")

    mean_db = float(m_mean.group(1))
    max_db = float(m_max.group(1))
    if mean_db < min_mean_db:
        raise ValueError(f"Audio too quiet ({mean_db:.1f} dB < {min_mean_db:.1f} dB)")
    if max_db > max_peak_db:
        raise ValueError(f"Audio clipping risk ({max_db:.1f} dB > {max_peak_db:.1f} dB)")

    return {
        "ok": True,
        "video": str(path),
        "width": width,
        "height": height,
        "duration_s": round(float(info["format"]["duration"]), 3),
        "size_bytes": int(info["format"]["size"]),
        "mean_volume_db": mean_db,
        "max_volume_db": max_db,
    }
