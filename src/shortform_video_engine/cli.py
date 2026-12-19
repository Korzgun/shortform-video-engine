"""Command-line entry point (`sfve`) for Voice-First short-form production."""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from .compositor import render_project
from .timeline import BeatSpec, build_timeline, load_timeline, save_timeline
from .validator import verify_video


def _plan_cmd(args: argparse.Namespace) -> dict:
    raw = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    specs = [BeatSpec(**item) for item in raw["beats"]]
    plan = build_timeline(specs, fps=int(raw.get("fps", 30)), width=int(raw.get("width", 1080)), height=int(raw.get("height", 1920)))
    saved = save_timeline(plan, args.out)
    return {"status": "planned", "timeline": str(saved), "total_dur_s": plan.total_dur_s, "beats": len(plan.beats)}


def _render_cmd(args: argparse.Namespace) -> dict:
    plan = load_timeline(args.timeline)
    out = render_project(plan, args.out, bgm_path=args.bgm)
    return verify_video(out, expected_width=plan.width, expected_height=plan.height)


def _demo_cmd(args: argparse.Namespace) -> dict:
    import subprocess

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sfve_demo_") as tmp:
        td = Path(tmp)
        palette = ("0x14213d", "0x2b2d42", "0x1d3557")
        freqs = (220, 294, 330)
        motions = ("zoom_in", "pan_right", "zoom_out")
        specs: list[BeatSpec] = []
        for i, (color, freq, motion) in enumerate(zip(palette, freqs, motions), start=1):
            img = td / f"scene_{i}.png"
            vo = td / f"vo_{i}.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:d=1", "-frames:v", "1", str(img)],
                check=True,
            )
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=1.2", "-ar", "48000", str(vo)],
                check=True,
            )
            specs.append(BeatSpec(beat_id=f"beat_{i}", audio_path=str(vo), visual_path=str(img), motion=motion))

        bgm = td / "bgm.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=110:duration=8", "-ar", "48000", str(bgm)],
            check=True,
        )
        plan = build_timeline(specs)
        tl_path = save_timeline(plan, out_dir / "timeline.json")
        mp4 = render_project(plan, out_dir / "demo_short.mp4", bgm_path=bgm)
        report = verify_video(mp4)
        report["timeline"] = str(tl_path)
        return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sfve", description="Short-Form Video Engine CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Build Voice-First timeline.json from a JSON spec")
    p_plan.add_argument("--spec", required=True, help="Input spec JSON file")
    p_plan.add_argument("--out", default="timeline.json", help="Output timeline JSON path")

    p_render = sub.add_parser("render", help="Render vertical MP4 from timeline.json")
    p_render.add_argument("--timeline", required=True, help="Input timeline.json path")
    p_render.add_argument("--out", required=True, help="Output MP4 file")
    p_render.add_argument("--bgm", default=None, help="Optional background music track")

    p_verify = sub.add_parser("verify", help="Verify MP4 dimensions, codecs, and audio loudness")
    p_verify.add_argument("video", help="MP4 path to inspect")

    p_demo = sub.add_parser("demo", help="Generate synthetic assets and render a full 9:16 sample short")
    p_demo.add_argument("--out-dir", default="demo_output", help="Directory for demo artifacts")

    args = parser.parse_args(argv)
    if args.cmd in {"render", "verify", "demo"} and (not shutil.which("ffmpeg") or not shutil.which("ffprobe")):
        raise SystemExit("ffmpeg and ffprobe must be installed and on PATH.")

    if args.cmd == "plan":
        res = _plan_cmd(args)
    elif args.cmd == "render":
        res = _render_cmd(args)
    elif args.cmd == "verify":
        res = verify_video(args.video)
    else:
        res = _demo_cmd(args)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
