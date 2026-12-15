#!/usr/bin/env python3
"""VoiceMirror launcher — the entry point for the per-OS packaged app.

This file is stdlib-only on purpose. It is what PyInstaller bundles into
VoiceMirror.exe (Windows) / VoiceMirror.app (macOS) / VoiceMirror (Linux).

It does NOT import torch, whisper, numpy or any heavy library — those are
not in the download. Instead, on first run it:
  1. Checks this machine (Windows / macOS / Linux, NVIDIA GPU or not)
  2. Creates .venv next to the app and downloads ONLY the torch this
     machine needs (CUDA if GPU, CPU-only if not) + the other libraries
  3. Launches the real app (voice_mirror/app.py) inside that .venv

Next runs: the runtime is already there, so it just opens the app window.
"""
import os
import sys
import tkinter as tk
from pathlib import Path

# The bundled files live in _MEIPASS when frozen (a temp folder PyInstaller
# deletes on exit), or next to this file from source. bootstrap.py works
# out the right folder — use ITS answer, never sys.executable, because
# for a --onefile app sys.executable points at the temp extracted binary
# while the file the user double-clicked lives somewhere else entirely.
if getattr(sys, "frozen", False):
    ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.argv[0]).resolve().parent))
else:
    ROOT = Path(__file__).resolve().parent

sys.path.insert(0, str(ROOT))

from voice_mirror.bootstrap import (  # noqa: E402
    APP_DATA_DIR, BUNDLE_DIR, child_env, ensure_runtime, has_nvidia_gpu,
    sync_latest_code, sync_requirements,
)

ROOT = BUNDLE_DIR


def main():
    # Small progress window, so the user sees something while the
    # first-run download happens — not a silent terminal.
    # No display (e.g. SSH / headless)? Fall back to console messages.
    try:
        root = tk.Tk()
    except Exception:
        root = None
    if root is not None:
        root.title("VoiceMirror — setting up")
        root.geometry("420x140")
        tk.Label(root, text="VoiceMirror is setting up for this computer…",
                 wraplength=380, justify="left").pack(pady=12, padx=12)
        status = tk.Label(root, text="Checking your system…", fg="grey",
                          wraplength=380, justify="left")
        status.pack(pady=4, padx=12)
        root.update()
    else:
        status = None

    def say(msg):
        if status is not None:
            status.config(text=msg)
            root.update()
        print(f"[VoiceMirror] {msg}", flush=True)

    gpu = has_nvidia_gpu()
    say("GPU found — downloading CUDA version…" if gpu
        else "No GPU — downloading CPU version…")
    vp = ensure_runtime()
    if vp is None:
        say("Setup failed. Install Python 3.12 first, then open VoiceMirror again.")
        if root is not None:
            tk.Button(root, text="Close", command=root.destroy).pack(pady=8)
            root.mainloop()
        return 1

    # Auto-update (v0.1.17): if a newer GitHub Release exists, download
    # its tiny source archive into APP_DATA_DIR/app and run THAT code
    # instead of the frozen bundle. Offline, or if already up to date,
    # this just returns the existing code dir. First run (no app dir
    # yet) returns BUNDLE_DIR, so the bundled code is the baseline.
    say("Checking for updates…")
    code_dir = sync_latest_code(say=say)
    sync_requirements(code_dir, vp, say=say)

    say("Setup done — opening VoiceMirror…")
    if root is not None:
        root.destroy()

    # Launch the real GUI inside the venv python.
    # install.py lives in code_dir (the auto-updated app folder, or
    # BUNDLE_DIR on first run) — NOT in the temp _MEIPASS folder when
    # frozen. That was the v0.1.7 bug, and the updater keeps it fixed.
    import subprocess
    # Strip PyInstaller's TCL_LIBRARY/TK_LIBRARY (Tcl 9.0.4): the child is
    # a normal python whose _tkinter needs its own Tcl (8.6.16) — inheriting
    # them crashes tk.Tk() with a Tcl version conflict. See child_env().
    env = child_env({
        "PYTHONPATH": str(code_dir) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "VOICEMIRROR_DATA_DIR": str(APP_DATA_DIR),
    })
    return subprocess.run([str(vp), str(code_dir / "install.py")], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
