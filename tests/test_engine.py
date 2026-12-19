"""Unit and end-to-end FFmpeg integration tests for shortform-video-engine."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from shortform_video_engine.cli import main as sfve_main
from shortform_video_engine.compositor import build_scene_filtergraph
from shortform_video_engine.timeline import (
    BeatSpec,
    TimelineBeat,
    build_timeline,
    load_timeline,
    save_timeline,
    verify_no_overlap,
)


class TestShortformVideoEngine(unittest.TestCase):
    def test_build_timeline_locks_continuous_visuals_and_voice_gaps(self) -> None:
        specs = [
            BeatSpec("hook", "a1.wav", "s1.png", motion="zoom_in", pause_after_s=0.4),
            BeatSpec("body", "a2.wav", "s2.png", motion="pan_right", pause_after_s=0.3),
            BeatSpec("outro", "a3.wav", "s3.png", motion="zoom_out", pause_after_s=0.5),
        ]
        durations = {"a1.wav": 2.0, "a2.wav": 3.5, "a3.wav": 1.8}
        plan = build_timeline(specs, duration_fn=lambda p: durations[p])

        self.assertEqual(len(plan.beats), 3)
        self.assertEqual(plan.beats[0].visual_start_s, 0.0)
        self.assertEqual(plan.beats[-1].visual_end_s, plan.total_dur_s)
        for prev, cur in zip(plan.beats, plan.beats[1:]):
            self.assertAlmostEqual(prev.visual_end_s, cur.visual_start_s, places=3)
            self.assertGreaterEqual(cur.start_s - prev.end_s, 0.25)

        with tempfile.TemporaryDirectory() as tmp:
            p = save_timeline(plan, Path(tmp) / "timeline.json")
            reloaded = load_timeline(p)
            self.assertEqual(reloaded.total_dur_s, plan.total_dur_s)

    def test_verify_no_overlap_fails_closed(self) -> None:
        colliding = [
            TimelineBeat("b1", 0.5, 2.5, 2.0, 0.0, 2.5, "a1.wav", "s1.png", "zoom_in"),
            TimelineBeat("b2", 2.4, 4.0, 1.6, 2.5, 4.5, "a2.wav", "s2.png", "zoom_out"),
        ]
        with self.assertRaises(ValueError):
            verify_no_overlap(colliding)

        tight_gap = [
            TimelineBeat("b1", 0.5, 2.5, 2.0, 0.0, 2.5, "a1.wav", "s1.png", "zoom_in"),
            TimelineBeat("b2", 2.55, 4.0, 1.45, 2.5, 4.5, "a2.wav", "s2.png", "zoom_out"),
        ]
        with self.assertRaises(ValueError):
            verify_no_overlap(tight_gap, min_gap_s=0.15)

    def test_4k_supersampled_filtergraph_prevents_zoompan_shimmer(self) -> None:
        beat = TimelineBeat("b1", 0.5, 3.0, 2.5, 0.0, 3.2, "a1.wav", "s1.png", "zoom_in")
        vf = build_scene_filtergraph(beat, fps=30, width=1080, height=1920)
        self.assertIn("scale=4320:-2:flags=lanczos", vf)
        self.assertIn("zoompan=", vf)
        self.assertIn("s=1080x1920:fps=30", vf)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe required")
    def test_end_to_end_demo_render_and_compliance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc = sfve_main(["demo", "--out-dir", tmp])
            self.assertEqual(rc, 0)
            self.assertTrue((Path(tmp) / "timeline.json").is_file())
            mp4 = Path(tmp) / "demo_short.mp4"
            self.assertTrue(mp4.is_file())
            self.assertGreater(mp4.stat().st_size, 10_000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
