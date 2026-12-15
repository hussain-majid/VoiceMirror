"""All tunables for VoiceMirror in one place. Cross-platform: Linux, macOS, Windows."""

import os
import platform
import sys
from pathlib import Path

# BASE_DIR is where downloaded character files (assets/) and generated
# audio (outputs/) live. It MUST be persistent.
# From source: the repo folder. When frozen (PyInstaller --onefile):
# __file__ points inside PyInstaller's TEMP folder (_MEIPASS), which is
# DELETED when the app quits — so assets/outputs would vanish on every
# launch. Use the same per-user folder as bootstrap.py instead:
#   macOS:   ~/Library/Application Support/VoiceMirror
#   Windows: %APPDATA%/VoiceMirror
#   Linux:   ~/.local/share/VoiceMirror
if _env_data_dir := os.environ.get("VOICEMIRROR_DATA_DIR"):
    # Passed by the frozen launcher to its (unfrozen) venv python child.
    # Without this, the child sees frozen == False and puts assets back
    # in the temp _MEI folder, which is deleted on exit.
    BASE_DIR = Path(_env_data_dir)
elif getattr(sys, "frozen", False):
    _system = platform.system()
    if _system == "Darwin":
        BASE_DIR = Path.home() / "Library" / "Application Support" / "VoiceMirror"
    elif _system == "Windows":
        BASE_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "VoiceMirror"
    else:
        BASE_DIR = Path.home() / ".local" / "share" / "VoiceMirror"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# Default character — changed from the GUI dropdown. See characters.py for all 26.
AGENT = "clove"

# --- Models (same as the Colab notebook that proved this pipeline) ---
TTS_MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
WHISPER_MODEL = "small"          # tiny = faster, small = recommended, base = middle
WHISPER_DEVICE = "auto"          # auto -> cuda if available else cpu
RVC_REPO = "fox3000foxy/valorant_rvc"
REF_DATASET = "fox3000foxy/valorant-ljspeech-piper"


def cuda_vram_gb() -> float:
    """Total VRAM of GPU 0 in GiB, or 0.0 if there is no CUDA GPU.

    Used to keep the 3-model pipeline inside small GPUs: on a 4 GB card
    (e.g. GTX 1650, 3.63 GiB usable) Qwen3-TTS fp16 alone takes ~1.2 GB,
    so Whisper and RVC must stay off VRAM or the load OOMs.
    """
    try:
        import torch

        if torch.cuda.is_available():
            return torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
    except Exception:  # noqa: BLE001 - no GPU / torch not ready yet
        pass
    return 0.0


def agent_paths(agent: str):
    """Paths for a given character, filled in by download_assets.py --agent <name>."""
    return {
        "ref_audio": ASSETS_DIR / f"{agent}_ref_24k.wav",
        "ref_text": ASSETS_DIR / f"{agent}_ref_text.txt",
        "rvc_model": ASSETS_DIR / f"{agent}.pth",
        "rvc_index": ASSETS_DIR / f"{agent}.index",
    }


# Backwards-compatible defaults for the default agent (clove).
REF_AUDIO = agent_paths(AGENT)["ref_audio"]
REF_TEXT_FILE = agent_paths(AGENT)["ref_text"]
RVC_MODEL = agent_paths(AGENT)["rvc_model"]
RVC_INDEX = agent_paths(AGENT)["rvc_index"]

# --- Voice tuning ---
PITCH_SHIFT = 0          # try 0 first; +1/+2 higher, -1/-2 deeper
INDEX_INFLUENCE = 0.66   # 0.5-0.75 is usually the sweet spot

# --- Mic / sentence detection ---
SAMPLE_RATE = 16000      # Whisper input rate
SILENCE_SECONDS = 0.5    # was 0.9 — shorter wait = sentences trigger sooner
MIN_SPEECH_SECONDS = 0.6 # ignore shorter blips
MAX_SPEECH_SECONDS = 20.0
SILENCE_RMS = 0.01       # crude energy threshold; raise in noisy rooms

# --- Output (per OS — see voice_mirror/virtual_mic.py) ---
SYSTEM = platform.system()  # Linux / Windows / Darwin
VIRTUAL_MIC = {
    "Linux": "CloveVoiceMic",
    "Windows": "CABLE Output (VB-Audio Virtual Cable)",
    "Darwin": "BlackHole 2ch",
}.get(SYSTEM, "CloveVoiceMic")
VIRTUAL_SINK = "CloveVoiceSink"  # Linux only, kept for backwards compat
MONITOR_LOCAL = False    # also play the cloned audio on your own speakers

TEST_LINES = [
    "Oi, they're rushing A site! Drop a smoke right now, yeah?",
    "No way you just clutched that, you absolute legend!",
    "Hold on, hold on, I've got my ult ready — don't die on me yet.",
]
