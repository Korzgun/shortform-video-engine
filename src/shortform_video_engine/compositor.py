"""4K supersampled subpixel-smooth FFmpeg vertical compositor and 3-layer mixer."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .timeline import TimelineBeat, TimelinePlan, verify_no_overlap

_SUPPORTED_MOTIONS = frozenset({"zoom_in", "zoom_out", "pan_right", "static"})


def build_scene_filtergraph(beat: TimelineBeat, *, fps: int, width: int, height: int) -> str:
    """Build 4K supersampled Ken Burns filtergraph avoiding subpixel zoompan shimmer."""
    if beat.motion not in _SUPPORTED_MOTIONS:
        raise ValueError(f"Unsupported motion '{beat.motion}'. Expected one of {sorted(_SUPPORTED_MOTIONS)}")
    dur = max(0.2, beat.visual_end_s - beat.visual_start_s)
    frames = max(2, int(round(dur * fps)))
    super_w = width * 4  # 4320px at 1080x1920 eliminates integer zoompan jitter

    base = f"scale={super_w}:-2:flags=lanczos,pad={super_w}:{super_w * height // width}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    if beat.motion == "static":
        return f"{base},scale={width}:{height}:flags=lanczos,setsar=1"
    if beat.motion == "zoom_out":
        zp = f"z='max(1.0,1.12-0.12*(on/{frames}))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    elif beat.motion == "pan_right":
        zp = f"z='1.10':x='(iw-iw/zoom)*(on/{frames})':y='ih/2-(ih/zoom/2)'"
    else:
        zp = f"z='min(1.12,1.0+0.12*(on/{frames}))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"

    return f"{base},zoompan={zp}:d={frames}:s={width}x{height}:fps={fps},setsar=1"


def render_scene_clip(
    beat: TimelineBeat,
    output_mp4: Path,
    *,
    fps: int,
    width: int,
    height: int,
    ffmpeg_bin: str = "ffmpeg",
) -> Path:
    """Render a single silent scene clip from image or video asset."""
    dur = max(0.2, round(beat.visual_end_s - beat.visual_start_s, 3))
    vf = build_scene_filtergraph(beat, fps=fps, width=width, height=height)
    visual = Path(beat.visual_path)
    is_image = visual.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    cmd = [ffmpeg_bin, "-y", "-v", "error"]
    if is_image and beat.motion == "static":
        cmd.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", str(visual)])
    elif is_image:
        cmd.extend(["-i", str(visual)])
    else:
        cmd.extend(["-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", str(visual)])
    cmd.extend(
        [
            "-an",
            "-vf",
            vf,
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(output_mp4),
        ]
    )
    subprocess.run(cmd, check=True, timeout=180)
    return output_mp4


def mix_audio_and_mux(
    plan: TimelinePlan,
    silent_video: Path,
    output_mp4: Path,
    *,
    bgm_path: str | Path | None = None,
    bgm_gain: float = 0.16,
    target_lufs: float = -16.0,
    ffmpeg_bin: str = "ffmpeg",
) -> Path:
    """Align voiceover beats to exact millisecond offsets, sidechain-duck BGM, and mux H.264/AAC."""
    verify_no_overlap(plan.beats)
    cmd = [ffmpeg_bin, "-y", "-v", "error", "-i", str(silent_video)]
    filters: list[str] = []
    vo_labels: list[str] = []

    for idx, beat in enumerate(plan.beats, start=1):
        cmd.extend(["-i", str(beat.audio_path)])
        delay_ms = int(round(beat.start_s * 1000))
        lbl = f"vo{idx}"
        filters.append(f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[{lbl}]")
        vo_labels.append(f"[{lbl}]")

    if len(vo_labels) == 1:
        filters.append(f"{vo_labels[0]}apad=whole_dur={plan.total_dur_s:.3f}[vo_bus]")
    else:
        filters.append(
            f"{''.join(vo_labels)}amix=inputs={len(vo_labels)}:normalize=0:dropout_transition=0,"
            f"apad=whole_dur={plan.total_dur_s:.3f}[vo_bus]"
        )

    if bgm_path:
        bgm_idx = len(plan.beats) + 1
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
        filters.append(
            f"[{bgm_idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"atrim=0:{plan.total_dur_s:.3f},volume={bgm_gain:.3f}[bgm_raw]"
        )
        filters.append("[vo_bus]asplit=2[vo_sc][vo_main]")
        filters.append("[bgm_raw][vo_sc]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=250[bgm_duck]")
        filters.append("[vo_main][bgm_duck]amix=inputs=2:normalize=0:dropout_transition=0[mix_raw]")
    else:
        filters.append("[vo_bus]acopy[mix_raw]")

    filters.append(f"[mix_raw]loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=9,atrim=0:{plan.total_dur_s:.3f}[aout]")
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_mp4),
        ]
    )
    subprocess.run(cmd, check=True, timeout=180)
    return output_mp4


def render_project(
    plan: TimelinePlan,
    output_mp4: str | Path,
    *,
    bgm_path: str | Path | None = None,
    ffmpeg_bin: str = "ffmpeg",
) -> Path:
    """Render all timeline scenes, concatenate cleanly, and mux Voice-First audio."""
    verify_no_overlap(plan.beats)
    out = Path(output_mp4)
    with tempfile.TemporaryDirectory(prefix="sfve_") as tmp:
        tmp_dir = Path(tmp)
        clips: list[Path] = []
        for idx, beat in enumerate(plan.beats):
            clip = tmp_dir / f"scene_{idx:02d}.mp4"
            render_scene_clip(beat, clip, fps=plan.fps, width=plan.width, height=plan.height, ffmpeg_bin=ffmpeg_bin)
            clips.append(clip)

        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{c.resolve()}'" for c in clips) + "\n", encoding="utf-8")
        silent = tmp_dir / "silent.mp4"
        subprocess.run(
            [ffmpeg_bin, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(silent)],
            check=True,
            timeout=120,
        )
        return mix_audio_and_mux(plan, silent, out, bgm_path=bgm_path, ffmpeg_bin=ffmpeg_bin)
