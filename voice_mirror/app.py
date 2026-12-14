"""VoiceMirror — full GUI, no terminal needed. Linux, macOS, Windows.

Everything the user needs is a button in this window:
  1. Pick a character
  2. Download Character  — downloads that character's clip + RVC model
  3. Setup Virtual Mic   — creates the virtual mic for your OS
  4. Test Voice / Start Listening — speak, the character speaks

First run: just open the app (double-click VoiceMirror / run.py) and click
the buttons in order. No terminal, no pip, no commands.
"""
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from characters import CHARACTERS  # noqa: E402

from .audio_in import MicListener
from .config import BASE_DIR, TEST_LINES, VIRTUAL_MIC, agent_paths
from .transcribe import Transcriber
from .tts_rvc import CloveVoice
from .virtual_mic import VIRTUAL_MIC_NAMES, current_os, find_sink_device, play_to_virtual_mic


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("VoiceMirror — Clone Any Voice")
        root.geometry("680x640")

        self.listening = False
        self.models = None
        self._jobs: queue.Queue = queue.Queue()
        self._counter = 0
        self.agent = tk.StringVar(value="clove")

        tk.Label(root, text="VoiceMirror — Any voice. One sample. Same to same.",
                 font=("Helvetica", 13, "bold")).pack(pady=6)
        tk.Label(root, text="Speak Hindi / English — the other side hears your character",
                 fg="grey").pack()

        # --- Character ---
        char_row = tk.Frame(root)
        char_row.pack(pady=6)
        tk.Label(char_row, text="Character:").pack(side=tk.LEFT)
        self.char_box = ttk.Combobox(char_row, values=[c[1] for c in CHARACTERS],
                                     state="readonly", width=18)
        self.char_box.set("Clove")
        self.char_box.pack(side=tk.LEFT, padx=4)
        self.char_box.bind("<<ComboboxSelected>>", self._on_character_change)
        self.char_style = tk.Label(char_row, text="Playful, Scottish accent",
                                   fg="grey")
        self.char_style.pack(side=tk.LEFT, padx=6)

        # --- Setup panel: no terminal needed ---
        setup = tk.LabelFrame(root, text="Setup — click in order, first time only", padx=8, pady=6)
        setup.pack(padx=10, pady=4, fill=tk.X)
        self.status_char = tk.Label(setup, text="Character files: …")
        self.status_char.pack(anchor="w")
        self.status_mic = tk.Label(setup, text="Virtual mic: …")
        self.status_mic.pack(anchor="w")
        self.status_models = tk.Label(setup, text="Voice models: not loaded yet")
        self.status_models.pack(anchor="w")

        sbtns = tk.Frame(setup)
        sbtns.pack(pady=4)
        self.dl_btn = tk.Button(sbtns, text="1. Download Character", width=20,
                                command=self.download_character)
        self.dl_btn.pack(side=tk.LEFT, padx=4)
        self.mic_btn = tk.Button(sbtns, text="2. Setup Virtual Mic", width=20,
                                 command=self.setup_virtual_mic)
        self.mic_btn.pack(side=tk.LEFT, padx=4)
        tk.Button(sbtns, text="Refresh", width=10,
                  command=self.refresh_status).pack(side=tk.LEFT, padx=4)

        self.progress = ttk.Progressbar(root, mode="indeterminate")
        self.progress.pack(padx=10, fill=tk.X)

        # --- Live panel ---
        btns = tk.Frame(root)
        btns.pack(pady=6)
        self.start_btn = tk.Button(btns, text="▶ Start Listening", width=18,
                                   command=self.toggle_listening)
        self.start_btn.pack(side=tk.LEFT, padx=4)
        tk.Button(btns, text="Test Voice", width=14,
                  command=self.test_voice).pack(side=tk.LEFT, padx=4)

        self.status = tk.Label(root, text="Idle.", fg="grey")
        self.status.pack()

        self.log = scrolledtext.ScrolledText(root, height=18, width=80)
        self.log.pack(padx=10, pady=6, fill=tk.BOTH, expand=True)
        self.log.insert(tk.END, "Welcome to VoiceMirror.\n"
                        "1. Pick a character above.\n"
                        "2. Click 'Download Character', wait for it to finish.\n"
                        "3. Click 'Setup Virtual Mic', wait for it to finish.\n"
                        f"4. In Zoom / WhatsApp / games, pick mic: {VIRTUAL_MIC}.\n"
                        "5. Click 'Start Listening', speak, pause — the character speaks.\n")

        self.mic: MicListener | None = None
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_status()

    # --- logging / status ---
    def say(self, msg: str):
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)
        print(msg, flush=True)

    def set_status(self, msg: str):
        self.status.config(text=msg)

    def refresh_status(self):
        paths = agent_paths(self.agent.get())
        ok_char = paths["ref_audio"].exists() and paths["rvc_model"].exists()
        self.status_char.config(
            text=f"Character files ({self.agent.get()}): {'✅ Ready' if ok_char else '❌ Not downloaded yet — click Download Character'}")
        ok_mic = find_sink_device() is not None
        mic_name = VIRTUAL_MIC_NAMES.get(current_os(), VIRTUAL_MIC)
        self.status_mic.config(
            text=f"Virtual mic ({mic_name}): {'✅ Ready' if ok_mic else '❌ Not set up yet — click Setup Virtual Mic'}")

    # --- Setup buttons (run in a thread so the GUI stays responsive) ---
    def download_character(self):
        agent = self.agent.get()
        self.dl_btn.config(state="disabled")
        self.progress.start()
        self.set_status(f"Downloading {agent}… this takes a few minutes, first time only.")
        self.say(f"Downloading {agent} — clip + RVC model…")
        def run():
            try:
                from download_assets import download_ref_clip, download_rvc
                download_ref_clip(agent)
                download_rvc(agent)
                self.say(f"✅ {agent} downloaded.")
            except Exception as e:  # noqa: BLE001
                self.say(f"ERROR downloading {agent}: {e}")
            finally:
                self.progress.stop()
                self.dl_btn.config(state="normal")
                self.refresh_status()
                self.set_status("Download finished. Next: Setup Virtual Mic.")
        threading.Thread(target=run, daemon=True).start()

    def setup_virtual_mic(self):
        system = current_os()
        self.mic_btn.config(state="disabled")
        self.progress.start()
        self.set_status("Setting up virtual mic…")
        self.say("Setting up virtual mic…")
        def run():
            try:
                if system == "Linux":
                    cmd = ["bash", str(ROOT / "scripts/setup_virtual_mic_linux.sh")]
                elif system == "Darwin":
                    cmd = ["bash", str(ROOT / "scripts/setup_virtual_mic_macos.sh")]
                else:  # Windows — needs Admin for VB-Cable; the script checks and tells the user
                    cmd = ["powershell", "-ExecutionPolicy", "Bypass", "-File",
                           str(ROOT / "scripts/setup_virtual_mic_windows.ps1")]
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                self.say((r.stdout or "") + (r.stderr or ""))
                if r.returncode == 0:
                    self.say("✅ Virtual mic set up.")
                else:
                    self.say("Virtual mic setup needs attention — see the message above. "
                             "On Windows, install VB-Cable as Administrator first.")
            except Exception as e:  # noqa: BLE001
                self.say(f"ERROR setting up virtual mic: {e}")
            finally:
                self.progress.stop()
                self.mic_btn.config(state="normal")
                self.refresh_status()
                self.set_status("Virtual mic setup finished.")
        threading.Thread(target=run, daemon=True).start()

    def _on_character_change(self, _event=None):
        name = self.char_box.get()
        agent, _n, _z, _f, _i, style = next(c for c in CHARACTERS if c[1] == name)
        self.char_style.config(text=style)
        if agent != self.agent.get():
            self.agent.set(agent)
            self.models = None
            self.say(f"Character changed to {name} ({agent}).")
            self.refresh_status()

    # --- models ---
    def ensure_models(self):
        if self.models is None:
            agent = self.agent.get()
            self.set_status(f"Loading voice for {agent} — first time downloads models, please wait…")
            self.root.update()
            self.say(f"Loading models for {agent}…")
            self.models = (Transcriber(), CloveVoice(agent=agent))
            self.status_models.config(text=f"Voice models: ✅ loaded for {agent}")
            self.set_status("Models ready.")
        return self.models

    # --- pipeline ---
    def on_sentence(self, audio: np.ndarray):
        self._jobs.put(("sentence", audio))

    def test_voice(self):
        self._jobs.put(("test", TEST_LINES[0]))

    def toggle_listening(self):
        if not self.listening:
            try:
                self.ensure_models()
            except Exception as e:  # noqa: BLE001
                self.say(f"ERROR: {e}\nClick 'Download Character' first if files are missing.")
                return
            self.mic = MicListener(on_sentence=self.on_sentence)
            self.mic.start()
            self.listening = True
            self.start_btn.config(text="■ Stop Listening")
            self.set_status("Listening — speak, then pause.")
            self.say("Listening…")
        else:
            if self.mic:
                self.mic.stop()
            self.listening = False
            self.start_btn.config(text="▶ Start Listening")
            self.set_status("Stopped.")
            self.say("Stopped listening.")

    def _worker_loop(self):
        out_dir = BASE_DIR / "outputs"
        while True:
            kind, payload = self._jobs.get()
            try:
                transcriber, voice = self.ensure_models()
                if kind == "sentence":
                    text, lang = transcriber.transcribe_to_english(payload)
                    if not text:
                        continue
                    self.say(f"You ({lang}): {text}")
                    self._counter += 1
                    wav, _sr = voice.speak(text, out_dir, tag=str(self._counter))
                else:
                    self.say(f"Test: {payload}")
                    wav, _sr = voice.speak(payload, out_dir, tag="test")
                self.say(f"{self.agent.get()} audio: {wav.name} — sending to virtual mic…")
                play_to_virtual_mic(wav)
                self.say(f"Sent to {VIRTUAL_MIC}.")
            except Exception as e:  # noqa: BLE001
                self.say(f"ERROR: {e}")

    def _on_close(self):
        if self.mic:
            self.mic.stop()
        self.root.destroy()


def _fix_venv_tcltk():
    """Help tkinter find init.tcl/tk.tcl inside uv / python-build-standalone venvs.

    uv's standalone Python compiles Tcl with a hardcoded /tools/deps
    prefix, so once the frozen launcher's TCL_LIBRARY/TK_LIBRARY are
    stripped (see bootstrap.child_env), Tcl inside a .venv still can't
    find init.tcl — its search list has no path under sys.base_prefix.
    Point it at the Tcl/Tk that ships with THIS python instead:
    <base_prefix>/lib/tcl8.6/init.tcl (or <base_prefix>/tcl/...).
    If the vars are already set (e.g. a system Python with working Tcl),
    leave them alone.
    """
    base = Path(sys.base_prefix)
    for env_key, marker, patterns in (
        ("TCL_LIBRARY", "init.tcl", ["tcl*/init.tcl", "tcltk/tcl*/init.tcl"]),
        ("TK_LIBRARY", "tk.tcl", ["tk*/tk.tcl", "tcltk/tk*/tk.tcl"]),
    ):
        if os.environ.get(env_key):
            continue
        for parent in (base / "lib", base / "tcl"):
            if not parent.is_dir():
                continue
            matches = []
            for pat in patterns:
                matches.extend(parent.glob(pat))
            if matches:
                # Highest version first (tcl9.0 before tcl8.6).
                os.environ[env_key] = str(sorted(matches, reverse=True)[0].parent)
                break
        # If nothing matched, leave the var unset: Tcl falls back to its
        # compiled-in library path, which beats pointing at a wrong
        # init.tcl (e.g. /usr/lib/blt2.5/init.tcl is NOT Tcl's init.tcl).


def main():
    _fix_venv_tcltk()
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
