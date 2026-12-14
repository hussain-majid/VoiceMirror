"""VoiceMirror bootstrap — small download, smart install.

This is the whole idea behind the v0.1.4+ installer:
  1. The download is tiny — just source code, no torch, no models.
  2. On first run this file checks the machine:
       - Windows / Linux / macOS?
       - NVIDIA GPU present? (nvidia-smi, /proc/driver/nvidia, lspci)
       - macOS -> always CPU (no NVIDIA GPU on a Mac).
  3. It then downloads ONLY what that machine needs:
       - GPU machine -> torch with CUDA (cu128, ~2-4 GB, fast on GPU)
       - CPU machine -> torch CPU-only (~200 MB, small, slower)
     plus the rest of requirements.txt (no torch in that file).
  4. Everything goes into a PERSISTENT per-user folder, so it is
     installed once and reused on every later run.

Stdlib only. It must run BEFORE torch / whisper / anything heavy
is imported, because those are exactly what it installs.

Why two folders? A PyInstaller --onefile app extracts itself to a
TEMP folder (_MEIPASS, e.g. /private/var/folders/.../_MEIxxxx) that
macOS/Windows DELETES when the app quits. Anything installed there
would be lost, and the app would re-download everything on every
launch. So:
  - BUNDLE_DIR = where the app's own files live right now
    (the temp _MEIPASS folder when frozen, the repo folder from source).
  - APP_DATA_DIR = where the .venv lives, forever:
      macOS:   ~/Library/Application Support/VoiceMirror
      Windows: %APPDATA%/VoiceMirror
      Linux:   ~/.local/share/VoiceMirror
      (from source: the repo folder, so .venv stays next to the code)
"""
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

# --- where the bundled files are (code, requirements.txt, install.py) ---
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.argv[0]).resolve().parent))
else:
    BUNDLE_DIR = Path(__file__).resolve().parent.parent
ROOT = BUNDLE_DIR  # back-compat name used by install.py / launcher

# --- where the runtime (.venv) lives, persistently ---
# First: the launcher (frozen exe) passes VOICEMIRROR_DATA_DIR to its
# child venv python, which is NOT frozen — without this, the child would
# see frozen == False and put .venv back in the temp _MEI folder.
_env_data_dir = os.environ.get("VOICEMIRROR_DATA_DIR")
if _env_data_dir:
    APP_DATA_DIR = Path(_env_data_dir)
    VENV_DIR = APP_DATA_DIR / ".venv"
elif getattr(sys, "frozen", False):
    if platform.system() == "Darwin":
        APP_DATA_DIR = Path.home() / "Library" / "Application Support" / "VoiceMirror"
    elif platform.system() == "Windows":
        APP_DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "VoiceMirror"
    else:
        APP_DATA_DIR = Path.home() / ".local" / "share" / "VoiceMirror"
    VENV_DIR = APP_DATA_DIR / ".venv"
else:
    APP_DATA_DIR = BUNDLE_DIR
    VENV_DIR = BUNDLE_DIR / ".venv"

MARKER = VENV_DIR / "voicemirror-runtime.json"

TORCH_GPU_INDEX = "https://download.pytorch.org/whl/cu128"
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"


def log(msg: str):
    print(f"[VoiceMirror] {msg}", flush=True)


def child_env(extra: dict | None = None) -> dict:
    """Env for spawning the venv python.

    The frozen launcher runs with PyInstaller's bundled Tcl/Tk (9.0.4),
    and the bootloader sets TCL_LIBRARY/TK_LIBRARY to its temp bundle
    folder. The child is a NORMAL python (e.g. uv's Python 3.12, whose
    _tkinter is built against Tcl 8.6.16) — if it inherits those vars it
    tries to load Tcl 9.0.4's init.tcl and dies with:
        _tkinter.TclError: version conflict for package "Tcl":
        have 9.0.4, need exactly 8.6.16
    So strip them: the child then finds its OWN Tcl, as it should.
    """
    env = dict(os.environ)
    for var in ("TCL_LIBRARY", "TK_LIBRARY", "TCLLIBPATH"):
        env.pop(var, None)
    # PyInstaller also leaks its bundled shared-library paths into the
    # child (LD_LIBRARY_PATH / DYLD_LIBRARY_PATH) and PYTHONHOME. The
    # bootloader saves the user's originals as <VAR>_ORIG — restore those,
    # otherwise drop the var so the venv python uses its own libraries.
    for var in ("PYTHONHOME", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
        orig = env.pop(f"{var}_ORIG", None)
        if orig is not None:
            env[var] = orig
        else:
            env.pop(var, None)
    if extra:
        env.update(extra)
    return env


def current_os() -> str:
    return platform.system()  # "Windows", "Linux", "Darwin"


def has_nvidia_gpu() -> bool:
    """True only if an NVIDIA GPU is actually usable on this machine."""
    if current_os() == "Darwin":
        return False  # macOS has no NVIDIA GPU support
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
    log(f"Runtime folder: {VENV_DIR}")
    if VENV_DIR.exists():
        shutil.rmtree(VENV_DIR)
    VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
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
                        str(BUNDLE_DIR / "requirements.txt")])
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
    env = child_env({
        "VOICEMIRROR_BOOTSTRAPPED": "1",
        "VOICEMIRROR_DATA_DIR": str(APP_DATA_DIR),
        "PYTHONPATH": str(BUNDLE_DIR) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    })
    r = subprocess.run([str(vp), str(BUNDLE_DIR / "install.py")], env=env)
    return r.returncode
