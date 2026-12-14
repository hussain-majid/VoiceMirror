#!/usr/bin/env python3
"""VoiceMirror launcher — double-click this file to open the app.

First run it installs the right runtime for YOUR machine (small download
first, then GPU torch if you have an NVIDIA GPU, CPU torch if not),
then it opens the app. Later runs just open the app.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from voice_mirror.bootstrap import launch_app

if __name__ == "__main__":
    sys.exit(launch_app())
