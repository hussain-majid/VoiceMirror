"""VoiceMirror bootstrap — small download, smart install.

This is the whole idea behind the v0.1.4 installer:
  1. The download is tiny — just source code, no torch, no models.
  2. On first run this file checks the machine:
       - Windows / Linux / macOS?
       - NVIDIA GPU present? (nvidia-smi, /proc/driver/nvidia, lspci)
       - macOS -> always CPU (no NVIDIA GPU on a Mac).
  3. It then downloads ONLY what that machine needs:
       - GPU machine -> torch with CUDA (cu128, ~2-4 GB, fast on GPU)
       - CPU machine -> torch CPU-only (~200 MB, small, slower)
     plus the rest of requirements.txt (no torch in that file).
  4. Everything goes into .venv next to the app. Next run, if the
     marker file matches this machine, it just launches — no reinstall.

Stdlib only. It must run BEFORE torch / whisper / anything heavy
is imported, because those are exactly what it installs.
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT / ".venv"
MARKER = ROOT / ".venv" / "voicemirror-runtime.json"

TORCH_GPU_INDEX = "https://download.pytorch.org/whl/cu128"
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"


def log(msg: str):
    print(f"[VoiceMirror] {msg}", flush=True)


def current_os() -> str:
    return platform.system()  # "Windows", "Linux", "Darwin"


def has_nvidia_gpu() -> bool:
    """True only if an NVIDIA GPU is actually usable on this machine."""
    if current_os() == "Darwin":
        return False  # macOS has no NVIDIA GPU support
    # 1. nvidia-smi is the reliable check on both Windows and Linux.
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            r = subprocess.run(
                [smi, "-L"], capture_output=True, text=True, timeout=15
            )
            if r.returncode == 0 and r.stdout.strip():
                log(f"GPU found: {r.stdout.strip().splitlines()[0]}")
                return True
        except Exception:
            pass
    # 2. Linux fallbacks, in case nvidia-smi is not on PATH.
    if current_os() == "Linux":
        if Path("/proc/driver/nvidia/version").exists():
            log("GPU found: /proc/driver/nvidia/version exists")
            return True
        lspci = shutil.which("lspci")
        if lspci:
            try:
                r = subprocess.run(
                    [lspci], capture_output=True, text=True, timeout=15
                )
                if "NVIDIA" in r.stdout.upper():
                    log("GPU found via lspci")
                    return True
            except Exception:
                pass
    log("No NVIDIA GPU detected — CPU mode.")
    return False


def find_python():
    """Find Python 3.12 / 3.11 / 3.10. Returns the command or ''."""
    candidates = ["python3.12", "python3.11", "python3.10", "python3", "python"]
    if current_os() == "Windows":
        candidates = ["py", "python"]
    for cmd in candidates:
        path = shutil.which(cmd)
        if not path:
            continue
        try:
            out = subprocess.run(
                [path, "--version"], capture_output=True, text=True, timeout=10
            ).stdout.strip()
            ver = out.replace("Python ", "")
            major, minor = (int(x) for x in ver.split(".")[:2])
            if (major, minor) in [(3, 12), (3, 11), (3, 10)]:
                return path
            if current_os() != "Windows":
                log(f"Found {out} at {path} — need 3.10-3.12, skipping.")
        except Exception:
            continue
    return ""


def venv_python() -> Path:
    if current_os() == "Windows":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def runtime_ready(gpu: bool) -> bool:
    """True if .venv exists, has the deps, and matches this machine's GPU/CPU."""
    if not venv_python().exists() or not MARKER.exists():
        return False
    try:
        info = json.loads(MARKER.read_text())
        if info.get("gpu") != gpu:
            log("GPU/CPU changed since last install — will reinstall torch.")
            return False
        # Quick import check, using the venv python itself.
        r = subprocess.run(
            [str(venv_python()), "-c",
             "import torch, faster_whisper, librosa; print('ok')"],
            capture_output=True, text=True, timeout=60,
        )
        return r.returncode == 0
    except Exception:
        return False


def install_runtime(gpu: bool, python_cmd: str) -> bool:
    """Create .venv and install torch (GPU or CPU) + the rest."""
    mode = "GPU (CUDA cu128)" if gpu else "CPU-only"
    log(f"Installing runtime — {mode} — this is a one-time download.")
    if VENV_DIR.exists():
        shutil.rmtree(VENV_DIR)
    r = subprocess.run([python_cmd, "-m", "venv", str(VENV_DIR)])
    if r.returncode != 0:
        log("ERROR: could not create .venv. Install Python 3.12 first.")
        return False
    vp = str(venv_python())
    subprocess.run([vp, "-m", "pip", "install", "-U", "pip"], check=False)
    index = TORCH_GPU_INDEX if gpu else TORCH_CPU_INDEX
    log(f"Downloading torch ({mode})…")
    r = subprocess.run([vp, "-m", "pip", "install", "torch",
                        "--index-url", index])
    if r.returncode != 0:
        if gpu:
            log("CUDA torch failed — falling back to CPU torch.")
            gpu = False
            r = subprocess.run([vp, "-m", "pip", "install", "torch",
                                "--index-url", TORCH_CPU_INDEX])
        if r.returncode != 0:
            log("ERROR: torch install failed.")
            return False
    log("Downloading the other libraries…")
    r = subprocess.run([vp, "-m", "pip", "install", "-r",
                        str(ROOT / "requirements.txt")])
    if r.returncode != 0:
        log("ERROR: requirements install failed.")
        return False
    MARKER.parent.mkdir(parents=True, exist_ok=True)
    MARKER.write_text(json.dumps({
        "gpu": gpu, "os": current_os(),
        "python": python_cmd,
    }, indent=2))
    log(f"Runtime ready — {mode}.")
    return True


def ensure_runtime() -> Path | None:
    """Make sure .venv exists for THIS machine. Returns venv python, or None."""
    gpu = has_nvidia_gpu()
    if runtime_ready(gpu):
        log("Runtime already installed for this machine — launching.")
        return venv_python()
    python_cmd = find_python()
    if not python_cmd:
        log("ERROR: Python 3.12 / 3.11 / 3.10 not found.")
        log("Install Python 3.12 from python.org, tick 'Add to PATH', then run again.")
        return None
    log(f"Using Python: {python_cmd}")
    if install_runtime(gpu, python_cmd):
        return venv_python()
    return None


def launch_app() -> int:
    """Ensure runtime, then run the GUI in the venv python. Returns exit code."""
    # If we are ALREADY the venv python and the runtime is ready, just run.
    if sys.prefix == str(VENV_DIR) and runtime_ready(has_nvidia_gpu()):
        from voice_mirror.app import main
        main()
        return 0
    vp = ensure_runtime()
    if vp is None:
        return 1
    if Path(sys.executable).resolve() == vp.resolve():
        from voice_mirror.app import main
        main()
        return 0
    # Re-launch ourselves under the venv python, so the GUI gets the deps.
    env = dict(os.environ)
    env["VOICEMIRROR_BOOTSTRAPPED"] = "1"
    r = subprocess.run([str(vp), str(ROOT / "install.py")], env=env)
    return r.returncode
