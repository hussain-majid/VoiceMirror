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
import queue
import threading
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
    APP_DATA_DIR, BUNDLE_DIR, child_env, ensure_runtime,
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
        root.title("VoiceMirror")
        background = "#161819"
        root.configure(bg=background)
        brand = ROOT / "assets" / "brand"
        mark = None
        try:
            root.iconphoto(True, tk.PhotoImage(file=str(brand / "voicemirror.png")))
            scale = 2 if root.winfo_fpixels("1i") >= 144 else 1
            mark = tk.PhotoImage(file=str(brand / f"startup-{scale}x.png"))
        except tk.TclError:
            pass  # Let setup continue on Tk builds without PNG support.
        root.minsize(420, 170)
        root.resizable(False, False)
        heading = tk.Label(root, text="VoiceMirror", image=mark, bg=background,
                           fg="#F2F1EC", font="TkHeadingFont")
        heading.pack(anchor="w", pady=(24, 6), padx=24)
        status = tk.Label(root, text="Checking your system...", fg="#ADB3B5",
                          bg=background, wraplength=376, justify="left")
        status.pack(anchor="w", pady=(4, 16), padx=24)
        root.update()
    else:
        status = None

    def say(msg):
        if status is not None:
            status.config(text=msg.replace("…", "..."))
            root.update()
        print(f"[VoiceMirror] {msg}", flush=True)

    # Keep the event loop responsive during cold installs and update checks.
    messages = queue.Queue()

    def prepare():
        try:
            messages.put(("status", "Checking your Python runtime..."))
            vp = ensure_runtime()
            if vp is None:
                raise RuntimeError("Check Python 3.10–3.12, venv and your network connection.")
            messages.put(("status", "Checking for updates..."))
            report = lambda text: messages.put(("status", text))
            code = sync_latest_code(say=report)
            sync_requirements(code, vp, say=report)
            messages.put(("ready", (vp, code)))
        except Exception as exc:
            messages.put(("error", str(exc)))

    threading.Thread(target=prepare, daemon=True).start()
    if root is not None:
        root.protocol("WM_DELETE_WINDOW", lambda: say("Please wait for setup to finish."))
    while True:
        if root is not None:
            root.update()
        try:
            kind, value = messages.get(timeout=0.03)
        except queue.Empty:
            continue
        if kind == "ready":
            vp, code_dir = value
            break
        say(value)
        if kind == "error":
            if root is not None:
                root.protocol("WM_DELETE_WINDOW", root.destroy)
                tk.Button(root, text="Close", command=root.destroy).pack(pady=6)
                root.mainloop()
            return 1

    say("Setup done — opening VoiceMirror...")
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

