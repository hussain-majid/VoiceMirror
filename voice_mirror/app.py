"""VoiceMirror desktop studio. Tk owns the UI, one worker owns the models."""
import math
import time
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from characters import BY_ID, CHARACTERS
from .config import BASE_DIR, TEST_LINES, VIRTUAL_MIC, agent_paths
from .virtual_mic import current_os, play_to_virtual_mic, route_ready

BG, PANEL, FIELD = "#10131d", "#1b2030", "#282f43"
INK, MUTED, MINT, CORAL = "#f5f6ff", "#b3bdd4", "#67edd0", "#ff998b"


def label(parent, text, size=10, color=INK, weight="normal", **options):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=("Helvetica", size, weight), **options)


def button(parent, text, command, color=FIELD):
    return tk.Button(parent, text=text, command=command, bg=color,
                     fg=INK if color == FIELD else BG, activebackground="#bbafff",
                     activeforeground=BG, disabledforeground="#78849d",
                     font=("Helvetica", 10, "bold"), relief="flat", bd=0,
                     padx=14, pady=8, highlightthickness=0, cursor="hand2")


class App:
    def __init__(self, root):
        self.root = root
        self.jobs = queue.Queue()
        self.events = queue.Queue()
        self.models = None
        self.agent = "clove"
        self.mic = None
        self.session = 0
        self.inputs = []
        self.busy = False
        self.route = self.files = False
        self.compact = False
        self.level = 0.0
        self.last_frame = time.monotonic()
        self.auto_fold = True
        root.title("VoiceMirror • 0.2")
        root.geometry("800x720")
        root.minsize(680, 580)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("TCombobox", padding=7, arrowsize=14, arrowcolor=MINT,
                        bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD)
        for key, color in (("fieldbackground", FIELD), ("background", FIELD),
                           ("selectbackground", FIELD), ("foreground", INK),
                           ("selectforeground", INK)):
            style.map("TCombobox", **{key: [("readonly", color), ("disabled", color)]})
        style.configure("Horizontal.TProgressbar", background=MINT, troughcolor=FIELD,
                        borderwidth=0, lightcolor=MINT, darkcolor=MINT)

        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=18, pady=(12, 0))
        self.wave = tk.Canvas(bar, width=86, height=38, bg=BG, highlightthickness=0)
        self.wave.pack(side="left")
        self.lines = [self.wave.create_line(4+6*i, 17, 4+6*i, 21, width=4,
                      capstyle="round", fill=("#82edda", "#80d9ff", "#b4a5ff")[i//5])
                      for i in range(14)]
        self.name = label(bar, "Clove", 14, INK, "bold")
        self.name.pack(side="left", padx=10)
        self.badge = label(bar, "SETUP", 9, MINT, "bold")
        self.badge.pack(side="left")
        self.fold = button(bar, "Compact", self.toggle_panel)
        self.fold.pack(side="right")
        self.start = button(bar, "Start listening", self.toggle, MINT)
        self.start.pack(side="right", padx=8)

        composer = tk.Frame(root, bg=FIELD, padx=12, pady=4)
        composer.pack(fill="x", padx=18, pady=(10, 0))
        label(composer, "Text", 10, MUTED, "bold").pack(side="left", padx=(0, 10))
        self.send = button(composer, "Speak  ↵", self.send_text)
        self.send.pack(side="right")
        self.entry = tk.Entry(composer, bg=FIELD, fg=INK, insertbackground=MINT,
                              relief="flat", font=("Helvetica", 12), width=16)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self.send_text)
        self.status = label(root, "", 10, MUTED, wraplength=540, justify="left")
        self.status.pack(fill="x", padx=18, pady=(7, 5))
        self.progress = ttk.Progressbar(root, mode="indeterminate")
        self.progress.pack(fill="x", padx=18)
        self.panel = tk.Frame(root, bg=BG)
        self.panel.pack(fill="both", expand=True)
        root.bind("<Escape>", self.escape)
        root.bind("<Control-space>", lambda e: self.start.invoke())
        root.bind("<Control-m>", self.toggle_panel)
        root.after(30, self.animate)
        label(self.panel, "VoiceMirror   /   Speak Hindi or English, or type a line in English.",
              11, MUTED).pack(fill="x", padx=24, pady=12)

        cards = tk.Frame(self.panel, bg=BG)
        cards.pack(fill="x", padx=24)
        cards.columnconfigure((0, 1), weight=1, uniform="cards")
        voice, audio = [tk.Frame(cards, bg=PANEL, padx=16, pady=14) for _ in range(2)]
        voice.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        audio.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        label(voice, "01    CHARACTER", 10, MINT, "bold").pack(fill="x")
        self.character = ttk.Combobox(voice, values=[c[1] for c in CHARACTERS],
                                      state="readonly", font=("Helvetica", 13))
        self.character.set("Clove")
        self.character.pack(fill="x", pady=(12, 6))
        self.character.bind("<<ComboboxSelected>>", self.change_voice)
        self.style = label(voice, BY_ID[self.agent][-1], 10, MUTED, height=2,
                           wraplength=255, justify="left")
        self.style.pack(fill="x")
        self.assets = label(voice, "")
        self.assets.pack(fill="x", pady=6)
        self.download = button(voice, "Download character", lambda: self.submit("download"))
        self.download.pack(fill="x", side="bottom")

        label(audio, "02    INPUT MICROPHONE", 10, MINT, "bold").pack(fill="x")
        self.input = ttk.Combobox(audio, state="readonly", font=("Helvetica", 13))
        self.input.pack(fill="x", pady=(12, 6))
        label(audio, f"In your call, select {VIRTUAL_MIC}.", 10, MUTED, height=2,
              wraplength=255, justify="left").pack(fill="x")
        self.output = label(audio, "")
        self.output.pack(fill="x", pady=6)
        self.setup = button(audio, "Set up virtual mic", lambda: self.submit("setup"))
        self.setup.pack(fill="x", side="bottom")

        controls = tk.Frame(self.panel, bg=PANEL, padx=16, pady=14)
        controls.pack(fill="x", padx=24, pady=12)
        label(controls, "Ctrl + Space   Listen     Esc   Stop", 10, MUTED).pack(side="left")
        self.test = button(controls, "Test voice", lambda: self.submit("test"))
        self.test.pack(side="left", padx=10)
        self.refresh = button(controls, "Refresh devices", self.scan)
        self.refresh.pack(side="left")
        label(self.panel, "SESSION LOG", 9, MUTED, "bold").pack(fill="x", padx=24)
        self.log = scrolledtext.ScrolledText(self.panel, height=4, width=40, wrap="word",
            bg=PANEL, fg=MUTED, relief="flat", padx=12, pady=8, state="disabled",
            font=("TkFixedFont", 10))
        self.log.pack(fill="both", expand=True, padx=24, pady=(6, 16))
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.worker, daemon=True).start()
        root.after(60, self.poll)
        self.scan()

    def toggle_panel(self, event=None):
        self.auto_fold = False
        self.compact = not self.compact
        if self.compact:
            self.full_size = self.root.geometry().split("+")[0].split("-")[0]
            self.panel.pack_forget()
            self.root.minsize(570, 168)
            self.root.geometry("600x175")
        else:
            self.root.minsize(680, 580)
            self.root.geometry(self.full_size)
            self.panel.pack(fill="both", expand=True)
        self.fold.config(text="Studio" if self.compact else "Compact")
        self.root.attributes("-topmost", self.compact)

    def animate(self):
        now = time.monotonic()
        elapsed = now - self.last_frame
        self.last_frame = now
        target = min(1.0, self.mic.level * 9) if self.mic else 0
        self.level += (target - self.level) * (1 - math.exp(-elapsed * (24 if target > self.level else 7)))
        for i, line in enumerate(self.lines):
            envelope = math.sin(math.pi * (i + 1) / 15)
            ripple = (1 + math.sin(now * 7 - i * .65)) / 2
            height = 1 + envelope * (2 + (10 if self.busy else self.level * 13) * (.35 + .65*ripple))
            self.wave.coords(line, 4+6*i, 19-height, 4+6*i, 19+height)
        self.root.after(16 if self.mic or self.busy or self.level > .01 else 140, self.animate)

    def escape(self, event=None):
        if self.mic:
            self.toggle()
        elif self.compact:
            self.toggle_panel()

    def send_text(self, event=None):
        line = self.entry.get().strip()
        if not line or self.busy or not (self.files and self.route):
            return
        if len(line) > 280:
            self.status.config(text="Shorten your line to 280 characters.", fg=CORAL)
            return
        self.entry.delete(0, "end")
        self.submit("text", line)

    def say(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def update_controls(self):
        locked = self.busy or self.mic is not None
        self.badge.config(text="LISTENING" if self.mic else "WORKING" if self.busy
                          else "READY" if self.files and self.route and self.inputs else "SETUP")
        for box in (self.character, self.input):
            box.config(state="disabled" if locked else "readonly")
        for btn in (self.download, self.setup, self.refresh):
            btn.config(state="disabled" if locked else "normal")
        ready = self.files and self.route and not locked
        self.send.config(state="normal" if self.files and self.route and not self.busy else "disabled")
        self.test.config(state="normal" if ready else "disabled")
        self.start.config(state="normal" if self.mic or (ready and self.inputs) else "disabled",
                          text="Stop listening" if self.mic else "Start listening",
                          bg=CORAL if self.mic else MINT)

    def check_files(self):
        paths = agent_paths(self.agent)
        self.files = all(paths[k].is_file() and paths[k].stat().st_size
                         for k in ("ref_audio", "ref_text", "rvc_model"))
        self.assets.config(text="Character ready" if self.files else "Character files needed",
                           fg=MINT if self.files else MUTED)
        self.download.config(text="Download again" if self.files else "Download character")

    def guide(self):
        steps = [(not self.files, "Download the selected character to get started."),
                 (not self.route, "Set up the virtual mic, then choose it in your call."),
                 (not self.inputs, "Connect an input microphone and refresh devices.")]
        self.status.config(text=next((s for needed, s in steps if needed),
                                     "Ready to listen. Test voice sends a sample to your call."), fg=INK)
        self.update_controls()

    def scan(self):
        self.check_files()
        previous = self.input.get()
        self.inputs = []
        try:
            import sounddevice as sd
            self.inputs = [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                           if d["max_input_channels"] and d["name"] != VIRTUAL_MIC]
            default = sd.default.device[0]
        except Exception as exc:
            self.say(f"Input unavailable: {exc}")
            if current_os() == "Linux":
                self.say("On Ubuntu, check libportaudio2 and run python3 install.py --check.")
            default = -1
        names = [f"{name}  [{i}]" for i, name in self.inputs]
        self.input["values"] = names
        if names:
            pick = next((j for j, (i, _) in enumerate(self.inputs) if i == default), 0)
            self.input.current(names.index(previous) if previous in names else pick)
        else:
            self.input.set("No microphone found")
        self.submit("scan")

    def change_voice(self, event):
        self.agent = CHARACTERS[self.character.current()][0]
        self.name.config(text=BY_ID[self.agent][1])
        self.style.config(text=BY_ID[self.agent][-1])
        self.check_files()
        self.guide()

    def submit(self, kind, payload=None):
        self.busy = True
        self.progress.start()
        self.update_controls()
        messages = {"text": "Generating speech for your call…", "download": "Downloading character files…", "setup": "Setting up virtual mic…",
                    "scan": "Checking audio devices…", "start": "Preparing voice models…",
                    "test": "Preparing test audio for your virtual mic…"}
        self.status.config(text=messages[kind], fg=INK)
        self.jobs.put((kind, self.agent, self.session, payload))

    def toggle(self):
        if self.mic is None:
            self.submit("start")
        else:
            self.session += 1
            self.mic.stop()
            self.mic = None
            if getattr(self, "busy", False):
                self.busy = False
                self.progress.stop()
            self.guide()
            self.say("Stopped listening.")

    def start_input(self):
        from .audio_in import MicListener
        session, agent = self.session, self.agent
        device = self.inputs[self.input.current()][0]
        mic = MicListener(lambda audio: self.jobs.put(("sentence", agent, session, audio)),
                          device=device)
        mic.start()
        self.mic = mic
        self.status.config(text="Listening. Speak, then pause to send.", fg=MINT)
        self.say(f"Listening on {self.input.get()}.")

    def poll(self):
        while not self.events.empty():
            kind, session, result = self.events.get_nowait()
            if session != self.session:
                continue
            if kind == "log":
                self.say(result)
                continue
            if kind != "sentence":
                self.busy = False
                self.progress.stop()
            try:
                if isinstance(result, Exception):
                    raise result
                if kind in ("scan", "setup"):
                    self.route = result
                    if not result and current_os() == "Linux":
                        self.say("Virtual mic offline. Click Set up virtual mic in your desktop session.")
                    self.output.config(text="Virtual mic ready" if result else "Virtual mic unavailable",
                                       fg=MINT if result else MUTED)
                if kind == "start":
                    self.start_input()
                elif kind != "sentence":
                    self.check_files()
                    if self.mic:
                        self.status.config(text="Listening. Speak, then pause to send.", fg=MINT)
                    else:
                        self.guide()
                    if kind == "scan" and self.auto_fold and self.files and self.route and self.inputs:
                        self.toggle_panel()
            except Exception as exc:
                if self.compact:
                    self.toggle_panel()
                self.say(f"{kind.capitalize()} failed: {exc}")
                if "out of memory" in str(exc).lower():
                    self.say("Close GPU-intensive apps and restart VoiceMirror.")
                self.status.config(text="Check the session log for details, then retry.", fg=CORAL)
            self.update_controls()
        self.root.after(60, self.poll)

    def setup_route(self):
        system = current_os()
        if system == "Windows":
            cmd = ["powershell", "-ExecutionPolicy", "Bypass", "-File",
                   str(ROOT / "scripts/setup_virtual_mic_windows.ps1")]
        else:
            script = "linux" if system == "Linux" else "macos"
            cmd = ["bash", str(ROOT / f"scripts/setup_virtual_mic_{script}.sh")]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        details = (result.stdout + result.stderr).strip()
        if result.returncode:
            raise RuntimeError(details or "Virtual mic setup failed.")
        self.events.put(("log", self.session, details))
        return route_ready()

    def release_models(self):
        if self.models is not None:
            import gc
            import torch
            self.models = None
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def worker(self):
        count = 0
        while True:
            kind, agent, session, audio = self.jobs.get()
            if session != self.session:
                continue
            result = None
            try:
                if kind == "scan":
                    result = route_ready()
                elif kind == "setup":
                    result = self.setup_route()
                elif kind == "download":
                    from download_assets import download_ref_clip, download_rvc
                    self.release_models()
                    download_ref_clip(agent)
                    download_rvc(agent)
                else:
                    if self.models is None or self.models[0] != agent:
                        self.release_models()
                        self.events.put(("log", session, "Loading models. First use may take several minutes."))
                        from .transcribe import Transcriber
                        from .tts_rvc import CloveVoice
                        self.models = (agent, Transcriber(), CloveVoice(agent=agent))
                    if kind in ("sentence", "test", "text"):
                        text = audio if kind == "text" else TEST_LINES[0]
                        if kind == "sentence":
                            text, lang = self.models[1].transcribe_to_english(audio)
                            if not text or session != self.session:
                                continue
                            self.events.put(("log", session, f"You ({lang}): {text}"))
                        count += 1
                        wav, _ = self.models[2].speak(text, BASE_DIR / "outputs", tag=str(count))
                        if session != self.session:
                            continue
                        play_to_virtual_mic(wav)
                        self.events.put(("log", session, f"Sent {wav.name} to {VIRTUAL_MIC}."))
            except Exception as exc:
                result = RuntimeError(str(exc) or type(exc).__name__)
            self.events.put((kind, session, result))

    def close(self):
        self.session += 1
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
