"""Voice-First deterministic timeline planner and hard zero-overlap gate."""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class BeatSpec:
    """Single audio-driven beat bound to a visual asset."""

    beat_id: str
    audio_path: str
    visual_path: str
    motion: str = "zoom_in"
    pause_after_s: float = 0.25


@dataclass(frozen=True)
class TimelineBeat:
    """Resolved beat timestamps aligned to exact probed audio duration."""

    beat_id: str
    start_s: float
    end_s: float
    audio_dur_s: float
    visual_start_s: float
    visual_end_s: float
    audio_path: str
    visual_path: str
    motion: str


@dataclass(frozen=True)
class TimelinePlan:
    """Full voice-first production timeline written to timeline.json."""

    version: str
    fps: int
    width: int
    height: int
    total_dur_s: float
    beats: list[TimelineBeat]

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "fps": self.fps,
            "width": self.width,
            "height": self.height,
            "total_dur_s": round(self.total_dur_s, 3),
            "beats": [asdict(b) for b in self.beats],
        }


def probe_duration(media_path: str | Path, *, ffprobe_bin: str = "ffprobe") -> float:
    """Return exact stream/container duration in seconds via ffprobe."""
    path = Path(media_path)
    if not path.is_file():
        raise FileNotFoundError(f"Media file not found: {path}")
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    dur = float(proc.stdout.strip())
    if dur <= 0.0:
        raise ValueError(f"Invalid media duration ({dur}) for {path}")
    return round(dur, 3)


def verify_no_overlap(beats: list[TimelineBeat], *, min_gap_s: float = 0.15) -> None:
    """Fail closed if any voice beats overlap or violate minimum breathing gap."""
    ordered = sorted(beats, key=lambda b: (b.start_s, b.end_s))
    prev: TimelineBeat | None = None
    for cur in ordered:
        if cur.end_s <= cur.start_s:
            raise ValueError(f"Beat '{cur.beat_id}' has non-positive span ({cur.start_s} -> {cur.end_s}).")
        if prev is not None:
            gap = cur.start_s - prev.end_s
            if gap < min_gap_s - 1e-6:
                raise ValueError(
                    f"Voice overlap/cramp between '{prev.beat_id}' (ends {prev.end_s:.3f}s) "
                    f"and '{cur.beat_id}' (starts {cur.start_s:.3f}s): gap={gap:.3f}s < {min_gap_s:.3f}s."
                )
        prev = cur


def build_timeline(
    specs: list[BeatSpec],
    *,
    lead_in_s: float = 0.35,
    tail_pad_s: float = 0.50,
    min_gap_s: float = 0.15,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    duration_fn=probe_duration,
) -> TimelinePlan:
    """Construct a gap-safe Voice-First TimelinePlan from ordered BeatSpecs."""
    if not specs:
        raise ValueError("At least one BeatSpec is required.")
    if lead_in_s < 0 or tail_pad_s < 0 or min_gap_s < 0.15:
        raise ValueError("Timings must be non-negative and min_gap_s >= 0.15.")

    resolved: list[TimelineBeat] = []
    cursor = round(lead_in_s, 3)
    for idx, spec in enumerate(specs):
        audio_dur = round(float(duration_fn(spec.audio_path)), 3)
        start_s = cursor
        end_s = round(start_s + audio_dur, 3)
        gap = max(min_gap_s, float(spec.pause_after_s))
        visual_start = 0.0 if idx == 0 else round(start_s - (min_gap_s * 0.5), 3)
        visual_end = round(end_s + (tail_pad_s if idx == len(specs) - 1 else gap * 0.5), 3)
        resolved.append(
            TimelineBeat(
                beat_id=spec.beat_id,
                start_s=start_s,
                end_s=end_s,
                audio_dur_s=audio_dur,
                visual_start_s=max(0.0, visual_start),
                visual_end_s=visual_end,
                audio_path=str(spec.audio_path),
                visual_path=str(spec.visual_path),
                motion=spec.motion,
            )
        )
        cursor = round(end_s + gap, 3)

    # Align seamless visual cuts across adjacent beats
    continuous: list[TimelineBeat] = []
    total_dur = round(resolved[-1].end_s + tail_pad_s, 3)
    for i, b in enumerate(resolved):
        v_start = 0.0 if i == 0 else continuous[-1].visual_end_s
        v_end = total_dur if i == len(resolved) - 1 else round((b.end_s + resolved[i + 1].start_s) / 2.0, 3)
        continuous.append(
            TimelineBeat(
                beat_id=b.beat_id,
                start_s=b.start_s,
                end_s=b.end_s,
                audio_dur_s=b.audio_dur_s,
                visual_start_s=v_start,
                visual_end_s=v_end,
                audio_path=b.audio_path,
                visual_path=b.visual_path,
                motion=b.motion,
            )
        )

    verify_no_overlap(continuous, min_gap_s=min_gap_s)
    return TimelinePlan(
        version="1.0",
        fps=fps,
        width=width,
        height=height,
        total_dur_s=total_dur,
        beats=continuous,
    )


def save_timeline(plan: TimelinePlan, output_path: str | Path) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def load_timeline(timeline_path: str | Path) -> TimelinePlan:
    raw = json.loads(Path(timeline_path).read_text(encoding="utf-8"))
    beats = [TimelineBeat(**b) for b in raw["beats"]]
    verify_no_overlap(beats)
    return TimelinePlan(
        version=str(raw.get("version", "1.0")),
        fps=int(raw.get("fps", 30)),
        width=int(raw.get("width", 1080)),
        height=int(raw.get("height", 1920)),
        total_dur_s=float(raw["total_dur_s"]),
        beats=beats,
    )
