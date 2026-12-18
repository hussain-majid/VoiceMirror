"""Background work for the studio. No Qt objects cross the audio boundary."""

import gc
import json
import queue
import shutil
import subprocess
import threading
import time
import urllib.request

from characters import BY_ID

from .bootstrap import BUNDLE_DIR, GITHUB_REPO, _parse_version
from .config import (
    BASE_DIR,
    INDEX_INFLUENCE,
    PITCH_SHIFT,
    TEST_LINES,
    VIRTUAL_MIC,
    agent_paths,
)
from .virtual_mic import current_os, output_name, play_to_virtual_mic, route_ready


def inventory():
    ready, indexed = set(), set()
    for agent in BY_ID:
        paths = agent_paths(agent)
        try:
            if all(paths[key].stat().st_size for key in ("ref_audio", "ref_text", "rvc_model")):
                ready.add(agent)
                if paths["rvc_index"].stat().st_size:
                    indexed.add(agent)
        except OSError:
            continue
    return ready, indexed


def devices():
    inputs, default, error = [], -1, ""
    try:
        import sounddevice as sd

        inputs = [
            (i, dev["name"])
            for i, dev in enumerate(sd.query_devices())
            if dev["max_input_channels"]
            and not dev["name"]
            .lower()
            .startswith(("clovevoice", "cable output", "blackhole", "voicemeeter output"))
        ]
        default = sd.default.device[0]
    except Exception as exc:  # noqa: BLE001 - device APIs expose backend-specific errors
        error = f"Input unavailable: {exc}"
    if current_os() == "Darwin" and not shutil.which("sox"):
        detail = "SoX is missing. In Settings, choose Set up virtual mic or run brew install sox."
        return inputs, default, f"{error} {detail}".strip(), False, VIRTUAL_MIC
    try:
        return inputs, default, error, route_ready(), output_name()
    except Exception as exc:  # noqa: BLE001 - allow browsing voices with no audio host
        return inputs, default, f"{error} Virtual mic unavailable: {exc}", False, VIRTUAL_MIC


def setup_route():
    system = current_os()
    scripts = BUNDLE_DIR / "scripts"
    if system == "Windows":
        cmd = [
            "powershell",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(scripts / "setup_virtual_mic_windows.ps1"),
        ]
    else:
        platform = "linux" if system == "Linux" else "macos"
        cmd = ["bash", str(scripts / f"setup_virtual_mic_{platform}.sh")]
        if system == "Darwin" and route_ready():
            cmd.append("--sox-only")
    result = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=300)
    details = (result.stdout + result.stderr).strip()
    if result.returncode:
        raise RuntimeError(details or "Virtual mic setup failed.")
    return details


def check_update():
    request = urllib.request.Request(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
        headers={"User-Agent": "VoiceMirror-Updater"},
    )
    with urllib.request.urlopen(request, timeout=6) as response:
        latest = json.load(response)["tag_name"]
    version = (BUNDLE_DIR / "version.txt").read_text().strip()
    if _parse_version(latest) > _parse_version(version):
        return (
            f"{latest} is available. Reopen the packaged launcher or update your source checkout."
        )
    return f"You're up to date ({version})."


def envelope(path):
    """RMS every 20 ms from the rendered signal, before virtual device gain."""
    import numpy as np
    import soundfile as sf

    data, rate = sf.read(path, dtype="float32", always_2d=True)
    step = rate // 50
    samples = np.pad(data.mean(axis=1), (0, -len(data) % step))
    return np.sqrt(np.mean(samples.reshape(-1, step) ** 2, axis=1))


class Studio:
    """Serial model ownership. Each capture generation owns its queued sentences."""

    def __init__(self):
        self.events = queue.Queue()
        self.jobs = queue.Queue()
        self.session = 0
        self.models = None
        self.tuning = (PITCH_SHIFT, INDEX_INFLUENCE)
        self.playback = None
        self.mic = None
        self._capture_lock = threading.Lock()
        self._stopping = None
        threading.Thread(target=self.worker, daemon=True).start()

    def submit(self, kind, agent, payload=None):
        self.jobs.put((kind, agent, self.session, payload))

    def stop(self):
        self.session += 1
        with self._capture_lock:
            if self.mic:
                self._stopping = threading.Thread(target=self.mic.stop, daemon=True)
                self.mic = None
                self._stopping.start()

    def close(self):
        self.stop()
        self.jobs.put(None)

    def start_input(self, agent, session, device):
        from .audio_in import MicListener

        mic = MicListener(
            lambda audio: self.jobs.put(("sentence", agent, session, audio)), device=device
        )
        if self._stopping:
            self._stopping.join()
        if session != self.session:
            return
        mic.start()
        with self._capture_lock:
            if session == self.session:
                self.mic = mic
                return
        mic.stop()

    def release_models(self):
        if self.models is not None:
            import torch

            self.models = None
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    def ensure_models(self, agent, session):
        if self.models is None:
            self.events.put(
                ("progress", session, "Loading voice models… First use can take several minutes.")
            )
            from .transcribe import Transcriber
            from .tts_rvc import CloveVoice

            self.models = (agent, Transcriber(), CloveVoice(agent=agent))
        elif self.models[0] != agent:
            self.events.put(("progress", session, "Preparing the new voice…"))
            _, transcriber, voice = self.models
            voice.select_voice(agent)
            self.models = (agent, transcriber, voice)

    def convert(self, kind, agent, session, payload):
        self.ensure_models(agent, session)
        if session != self.session:
            return
        if kind == "start":
            self.start_input(agent, session, payload)
            return
        _, transcriber, voice = self.models
        text = payload if kind == "text" else TEST_LINES[0]
        if kind == "sentence":
            self.events.put(("progress", session, "Transcribing…"))
            text, lang = transcriber.transcribe_to_english(payload)
            if not text or session != self.session:
                return
            self.events.put(("log", session, f"You ({lang}): {text}"))
        self.events.put(("progress", session, "Generating speech…"))
        voice.configure(*self.tuning)
        wav, _ = voice.speak(text, BASE_DIR / "outputs", tag=str(time.time_ns()))
        if session != self.session:
            return
        try:
            levels = envelope(wav)
        except (ImportError, OSError, RuntimeError):
            levels = ()
        if session != self.session:
            return
        self.playback = (time.monotonic(), levels)
        self.events.put(("progress", session, "Playing through the virtual mic…"))
        try:
            play_to_virtual_mic(wav)
        finally:
            self.playback = None
        self.events.put(("log", session, f"Sent {wav.name} to the virtual mic."))

    def worker(self):
        while job := self.jobs.get():
            kind, agent, session, payload = job
            if session != self.session:
                continue
            result = None
            try:
                if kind in ("scan", "setup"):
                    if kind == "setup":
                        self.events.put(("log", session, setup_route()))
                    self.events.put(("inventory", session, inventory()))
                    result = devices()
                elif kind == "download":
                    from download_assets import download_ref_clip, download_rvc

                    self.release_models()
                    download_ref_clip(agent)
                    download_rvc(agent)
                    result = inventory()
                else:
                    self.convert(kind, agent, session, payload)
            except Exception as exc:  # noqa: BLE001 - report worker failures on the UI thread
                result = RuntimeError(str(exc) or type(exc).__name__)
            self.events.put((kind, session, result))
