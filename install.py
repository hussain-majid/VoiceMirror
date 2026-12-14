#!/usr/bin/env python3
"""VoiceMirror installer + launcher — double-click / run this file.

Small download, smart install:
  - First run: checks your OS and whether you have an NVIDIA GPU,
    then downloads ONLY the torch you need (GPU/CUDA or CPU-only)
    plus the other libraries, into .venv. One-time, a few minutes.
  - Next runs: launches straight into the app, no reinstall.

Usage:
  python install.py            # install if needed, then launch the app
  python install.py --check    # only check GPU / Python / runtime, don't install
  python install.py --install  # only install, don't launch
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from voice_mirror.bootstrap import (  # noqa: E402
    child_env, current_os, ensure_runtime, find_python, has_nvidia_gpu,
    runtime_ready,
)

if __name__ == "__main__":
    if "--check" in sys.argv:
        gpu = has_nvidia_gpu()
        print(f"OS: {current_os()}")
        print(f"GPU: {'NVIDIA — will use CUDA torch' if gpu else 'none — will use CPU torch'}")
        print(f"Python: {find_python() or 'NOT FOUND (need 3.10-3.12)'}")
        print(f"Runtime ready: {runtime_ready(gpu)}")
        sys.exit(0)

    vp = ensure_runtime()
    if vp is None:
        sys.exit(1)
    if "--install" in sys.argv:
        print("Installed. Run `python install.py` to launch VoiceMirror.")
        sys.exit(0)

    # Launch the GUI under the venv python.
    import os
    import subprocess
    if Path(sys.executable).resolve() == vp.resolve():
        from voice_mirror.app import main
        main()
    else:
        # Strip PyInstaller's TCL_LIBRARY/TK_LIBRARY (see child_env):
        # the venv python must use its own Tcl, not the bundle's Tcl 9.
        env = child_env({
            "PYTHONPATH": str(Path(__file__).resolve().parent) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        })
        sys.exit(subprocess.run([str(vp), str(Path(__file__).resolve())], env=env).returncode)
