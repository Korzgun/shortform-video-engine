#!/usr/bin/env python3
"""1-command runnable Voice-First demo generating a compliant 9:16 MP4 under demo_output/."""

from __future__ import annotations

import json
from pathlib import Path

from shortform_video_engine.cli import main as sfve_main


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parent.parent / "demo_output"
    raise SystemExit(sfve_main(["demo", "--out-dir", str(out_dir)]))
