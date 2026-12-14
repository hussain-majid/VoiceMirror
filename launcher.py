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

from voice_mirror.bootstrap import APP_DATA_DIR, BUNDLE_DIR, child_env, ensure_runtime, has_nvidia_gpu  # noqa: E402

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

    say("Setup done — opening VoiceMirror…")
    if root is not None:
        root.destroy()

    # Launch the real GUI inside the venv python.
    # install.py lives in BUNDLE_DIR (the temp _MEIPASS folder when frozen),
    # NOT next to the file the user double-clicked — that was the v0.1.7 bug.
    import subprocess
    # Strip PyInstaller's TCL_LIBRARY/TK_LIBRARY (Tcl 9.0.4): the child is
    # a normal python whose _tkinter needs its own Tcl (8.6.16) — inheriting
    # them crashes tk.Tk() with a Tcl version conflict. See child_env().
    env = child_env({
        "PYTHONPATH": str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""),
        "VOICEMIRROR_DATA_DIR": str(APP_DATA_DIR),
    })
    return subprocess.run([str(vp), str(ROOT / "install.py")], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
