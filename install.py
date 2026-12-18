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
    runtime_ready, in_runtime,
)

if __name__ == "__main__":
    if "--check" in sys.argv:
        gpu = has_nvidia_gpu()
        print(f"OS: {current_os()}")
        print(f"GPU: {'NVIDIA — will use CUDA torch' if gpu else 'none — will use CPU torch'}")
        print(f"Python: {find_python() or 'NOT FOUND (need 3.10-3.12)'}")
        print(f"Runtime ready: {runtime_ready(gpu)}")
        if current_os() == "Linux":
            import shutil
            import subprocess
            for tool in ("pactl", "paplay"):
                print(f"{tool}: {shutil.which(tool) or 'missing (install pulseaudio-utils)'}")
            if shutil.which("pactl"):
                try:
                    result = subprocess.run(["pactl", "info"], capture_output=True, text=True, timeout=4)
                    print("Audio server:", result.stderr.strip() if result.returncode else "connected")
                except subprocess.TimeoutExpired:
                    print("Audio server timed out")
            if python := find_python():
                for probe, package in (("import tkinter", "python3-tk"),
                                       ("import ensurepip", "python3-venv"),
                                       ("import ctypes; ctypes.CDLL('libportaudio.so.2')", "libportaudio2")):
                    check = subprocess.run([python, "-c", probe], capture_output=True)
                    print(package, "OK" if not check.returncode else "missing or unavailable")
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
    if in_runtime():
        try:
            from voice_mirror.app import main
        except ImportError as exc:
            if current_os() == "Linux" and exc.name in ("tkinter", "_tkinter"):
                sys.exit("Tk unavailable. On Ubuntu install python3-tk for your Python version.")
            raise
        main()
    else:
        # Strip PyInstaller's TCL_LIBRARY/TK_LIBRARY (see child_env):
        # the venv python must use its own Tcl, not the bundle's Tcl 9.
        env = child_env({
            "PYTHONPATH": str(Path(__file__).resolve().parent) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        })
        sys.exit(subprocess.run([str(vp), str(Path(__file__).resolve())], env=env).returncode)
