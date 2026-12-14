#!/usr/bin/env python3
"""VoiceMirror launcher — double-click this file to open the app.

No terminal needed. If this is the first run, the app window itself has
buttons to download the character and set up the virtual mic.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from voice_mirror.app import main

if __name__ == "__main__":
    main()
