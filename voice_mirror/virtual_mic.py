"""Play generated audio into the virtual microphone — cross-platform.

Linux (Ubuntu):   PipeWire / PulseAudio null sink, created by
                  scripts/setup_virtual_mic_linux.sh
                  Sink: CloveVoiceSink  ->  Source: CloveVoiceMic
Windows:          VB-Audio Virtual Cable (free) — install it, then the
                  output device is "CABLE Input (VB-Audio Virtual Cable)".
                  Select "CABLE Output" as your mic in Zoom / games.
                  Or Voicemeeter — its VAIO input works the same way.
macOS:            BlackHole 2ch (free, via Homebrew) — output device
                  "BlackHole 2ch". Select "BlackHole 2ch" as your mic.
                  For Zoom etc. you may need a Multi-Output Device in
                  Audio MIDI Setup if you also want to hear yourself.

Linux uses the audio server directly, since ALSA may hide virtual sinks.
"""
import platform
import subprocess
import shutil

from pathlib import Path

from .config import MONITOR_LOCAL

# Output device names to look for, in order, per OS.
VIRTUAL_SINKS = {
    "Linux": ["CloveVoiceSink", "VoiceMirrorSink"],
    "Windows": ["CABLE Input", "Voicemeeter Input", "VoiceMirror"],
    "Darwin": ["BlackHole 2ch", "BlackHole 16ch", "VoiceMirror"],
}

# What the user picks as their microphone in the other app.
VIRTUAL_MIC_NAMES = {
    "Linux": "CloveVoiceMic",
    "Windows": "CABLE Output (VB-Audio Virtual Cable)",
    "Darwin": "BlackHole 2ch",
}


def current_os() -> str:
    return platform.system()  # Linux / Windows / Darwin


def route_ready() -> bool:
    if current_os() != "Linux":
        return find_sink_device() is not None
    if not shutil.which("paplay"):
        return False
    for kind, name in (("sinks", "CloveVoiceSink"), ("sources", "CloveVoiceMic")):
        try:
            result = subprocess.run(["pactl", "list", "short", kind], check=True,
                                    capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return False
        if not any(row.split()[1:2] == [name] for row in result.stdout.splitlines()):
            return False
    return True


def find_sink_device() -> int | None:
    import sounddevice as sd
    system = current_os()
    names = VIRTUAL_SINKS.get(system, [])
    devices = sd.query_devices()
    for wanted in names:
        for i, dev in enumerate(devices):
            if wanted.lower() in dev["name"].lower() and dev["max_output_channels"] > 0:
                return i
    return None


def list_output_devices() -> list[str]:
    import sounddevice as sd
    return [
        f"{i}: {d['name']}"
        for i, d in enumerate(sd.query_devices())
        if d["max_output_channels"] > 0
    ]


def play_to_virtual_mic(wav_path: Path, monitor: bool = MONITOR_LOCAL):
    if current_os() == "Linux":
        result = subprocess.run(["paplay", "--device=CloveVoiceSink", str(wav_path)],
                                capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Check the virtual mic setup.")
        if monitor:
            subprocess.run(["paplay", str(wav_path)], check=True, timeout=120)
        return
    import sounddevice as sd
    import soundfile as sf
    data, sr = sf.read(str(wav_path), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    sink = find_sink_device()
    if sink is None:
        system = current_os()
        setup = {
            "Linux": "Run scripts/setup_virtual_mic_linux.sh first, then restart the app.",
            "Windows": "Install VB-Audio Virtual Cable, restart, then restart the app.",
            "Darwin": "Install BlackHole 2ch (brew install blackhole-2ch), restart, then restart the app.",
        }[system]
        raise RuntimeError(
            f"Virtual audio device not found on {system}. {setup}\n"
            f"Output devices I can see:\n" + "\n".join(list_output_devices())
        )
    sd.play(data, sr, device=sink)
    sd.wait()
    if monitor:
        sd.play(data, sr)  # default output, so you can hear it yourself
        sd.wait()


def output_name() -> str:
    """Name to select in a call, including secondary sink choices."""
    system = current_os()
    if system == "Linux":
        return VIRTUAL_MIC_NAMES[system]
    sink = find_sink_device()
    if sink is not None:
        import sounddevice as sd
        name = sd.query_devices(sink)["name"]
        if "voicemeeter" in name.lower():
            return "Voicemeeter Output"
        if "blackhole" in name.lower() or "voicemirror" in name.lower():
            return name
    return VIRTUAL_MIC_NAMES[system]
