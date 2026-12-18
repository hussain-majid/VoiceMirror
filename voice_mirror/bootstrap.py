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
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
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

# --- auto-update (v0.1.17): the packaged binary has no updater built in
# before this version, so this is the last binary users ever need to
# download by hand. On every launch (frozen only) the launcher checks
# GitHub's latest Release tag; if it is NEWER than the code already
# running, it downloads the tiny source archive (~200 KB — video/ is
# NOT tracked in the repo, so the archive is just code) into
# APP_DATA_DIR/app and runs that instead. Users only get code from a
# published Release, never from untested main commits.
GITHUB_REPO = "hussain-majid/VoiceMirror"
APP_CODE_DIR = APP_DATA_DIR / "app"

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
                [path, "--version"], capture_output=True, text=True, timeout=10, env=child_env()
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


def in_runtime() -> bool:
    # Linux venv/bin/python often links to the system interpreter.
    return Path(sys.prefix).resolve() == VENV_DIR.resolve()


def runtime_ready(gpu: bool) -> bool:
    """True if .venv exists, has the deps, and matches this machine's GPU/CPU."""
    if not venv_python().exists() or not MARKER.exists():
        return False
    try:
        info = json.loads(MARKER.read_text())
        if info.get("requested_gpu", info.get("gpu")) != gpu:
            log("GPU/CPU changed since last install — will reinstall torch.")
            return False
        r = subprocess.run(
            [str(venv_python()), "-c",
             "import torch, faster_whisper, librosa; print('ok')"],
            capture_output=True, text=True, timeout=60, env=child_env(),
        )
        return r.returncode == 0
    except Exception:
        return False


def install_runtime(gpu: bool, python_cmd: str) -> bool:
    """Create .venv and install torch (GPU or CPU) + the rest."""
    def run(args, **kwargs):
        return subprocess.run(args, env=child_env(), **kwargs)

    requested_gpu = gpu
    mode = "GPU (CUDA cu128)" if gpu else "CPU-only"
    log(f"Installing runtime — {mode} — this is a one-time download.")
    log(f"Runtime folder: {VENV_DIR}")
    if in_runtime():
        log("Runtime needs repair. Run install.py from outside .venv.")
        return False
    if VENV_DIR.exists():
        shutil.rmtree(VENV_DIR)
    VENV_DIR.parent.mkdir(parents=True, exist_ok=True)
    r = run([python_cmd, "-m", "venv", str(VENV_DIR)])
    if r.returncode != 0:
        log("ERROR: could not create .venv. On Ubuntu install the matching python3-venv package.")
        return False
    vp = str(venv_python())
    run([vp, "-m", "pip", "install", "-U", "pip"], check=False)
    # On macOS install the matched torch wheels in the same resolution as RVC.
    if current_os() != "Darwin":
        index = TORCH_GPU_INDEX if gpu else TORCH_CPU_INDEX
        log(f"Downloading torch ({mode})…")
        r = run([vp, "-m", "pip", "install", "torch",
                            "--index-url", index])
        if r.returncode != 0:
            if gpu:
                log("CUDA torch failed — falling back to CPU torch.")
                gpu = False
                mode = "CPU-only"
                r = run([vp, "-m", "pip", "install", "torch",
                                    "--index-url", TORCH_CPU_INDEX])
            if r.returncode != 0:
                log("ERROR: torch install failed.")
                return False
    log("Downloading voice libraries…")
    r = run([vp, "-m", "pip", "install", "-r",
                        str(BUNDLE_DIR / "requirements.txt")])
    if r.returncode != 0:
        log("ERROR: requirements install failed.")
        return False
    MARKER.parent.mkdir(parents=True, exist_ok=True)
    MARKER.write_text(json.dumps({
        "requested_gpu": requested_gpu, "gpu": gpu, "os": current_os(),
        "python": python_cmd,
        "req_hash": hashlib.sha256((BUNDLE_DIR / "requirements.txt").read_bytes()).hexdigest(),
    }, indent=2))
    log(f"Runtime ready — {mode}.")
    return True


def ensure_runtime() -> Path | None:
    """Make sure .venv exists for THIS machine. Returns venv python, or None."""
    if current_os() == "Darwin":
        # Finder does not inherit the user's shell profile. Keep explicit
        # choices first, then look for Homebrew tools and python.org Python.
        paths = os.environ.get("PATH", "").split(os.pathsep)
        paths.extend(["/opt/homebrew/bin", "/usr/local/bin",
                      "/Library/Frameworks/Python.framework/Versions/3.12/bin"])
        os.environ["PATH"] = os.pathsep.join(dict.fromkeys(p for p in paths if p))
    gpu = has_nvidia_gpu()
    if runtime_ready(gpu):
        # Upgraded source checkouts can gain UI dependencies without rebuilding torch.
        if not getattr(sys, "frozen", False) and not in_runtime():
            sync_requirements(BUNDLE_DIR, venv_python())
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
    if in_runtime() and runtime_ready(has_nvidia_gpu()):
        from voice_mirror.app import main
        main()
        return 0
    vp = ensure_runtime()
    if vp is None:
        return 1
    if in_runtime():
        from voice_mirror.app import main
        main()
        return 0
    code_dir = sync_latest_code()
    sync_requirements(code_dir, vp)
    env = child_env({
        "VOICEMIRROR_BOOTSTRAPPED": "1",
        "VOICEMIRROR_DATA_DIR": str(APP_DATA_DIR),
        "PYTHONPATH": str(code_dir) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    })
    r = subprocess.run([str(vp), str(code_dir / "install.py")], env=env)
    return r.returncode


def _parse_version(tag: str) -> tuple[int, ...]:
    """'v0.1.17' -> (0, 1, 17). Unparseable tags sort as (0,) — never an upgrade."""
    try:
        return tuple(int(x) for x in tag.strip().lstrip("vV").split("."))
    except Exception:  # noqa: BLE001
        return (0,)


def _bundled_version() -> str:
    """Version baked into the binary (version.txt next to the repo root)."""
    for cand in (BUNDLE_DIR / "version.txt", APP_CODE_DIR / ".voicemirror-version"):
        try:
            if cand.exists():
                return cand.read_text().strip()
        except Exception:  # noqa: BLE001
            pass
    return ""


def sync_latest_code(say=log) -> Path:
    """Download the latest GitHub Release source into APP_DATA_DIR/app.

    Returns the code directory to run (APP_CODE_DIR if available, else BUNDLE_DIR).
    Safe offline: falls back to existing local code on any network error.
    Never downgrades: only updates when the latest Release tag is NEWER
    than both the bundled version and the version already downloaded.
    That matters because the latest Release can lag the binary — e.g. a
    v0.1.16 binary must not "update" itself back to the v0.1.14 release.
    """
    if not getattr(sys, "frozen", False):
        return BUNDLE_DIR  # running from a local git clone / source

    version_file = APP_CODE_DIR / ".voicemirror-version"
    try:
        current_ver = version_file.read_text().strip()
    except OSError:
        current_ver = ""
    bundled = _parse_version(_bundled_version())
    cached = _parse_version(current_ver)
    use_cache = cached > bundled and (APP_CODE_DIR / "install.py").is_file()
    fallback = APP_CODE_DIR if use_cache else BUNDLE_DIR
    baseline = cached if use_cache else bundled

    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            headers={"User-Agent": "VoiceMirror-Updater"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            latest_tag = json.loads(resp.read().decode("utf-8"))["tag_name"]
    except Exception:
        return fallback

    if not isinstance(latest_tag, str) or _parse_version(latest_tag) <= baseline:
        return fallback

    say(f"Updating VoiceMirror to {latest_tag}…")
    tmp_zip = APP_DATA_DIR / "update.zip"
    stage_dir = APP_DATA_DIR / "app_stage"
    old_dir = APP_DATA_DIR / "app_old"
    moved_old = False
    try:
        zip_url = f"https://github.com/{GITHUB_REPO}/archive/refs/tags/{latest_tag}.zip"
        req = urllib.request.Request(zip_url, headers={"User-Agent": "VoiceMirror-Updater"})
        tmp_zip.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_zip, "wb") as f:
            shutil.copyfileobj(resp, f)

        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        with zipfile.ZipFile(tmp_zip) as zf:
            # Zip-slip guard: GitHub archives are trusted, but never let
            # an entry escape the staging folder.
            for member in zf.infolist():
                if (stage_dir / member.filename).resolve().is_relative_to(stage_dir.resolve()):
                    zf.extract(member, stage_dir)
                else:
                    raise RuntimeError(f"Unsafe entry in update archive: {member.filename}")

        # GitHub zips wrap files in a single top-level folder (VoiceMirror-x.y.z/)
        extracted_root = next(p for p in stage_dir.iterdir() if p.is_dir())
        for name in ("install.py", "voice_mirror/app.py", "voice_mirror/bootstrap.py",
                     "requirements.txt", "version.txt"):
            if not (extracted_root / name).is_file():
                raise RuntimeError(f"Update archive missing {name}")
        if (extracted_root / "version.txt").read_text().strip() != latest_tag:
            raise RuntimeError("Version does not match release")
        for source in extracted_root.rglob("*.py"):
            compile(source.read_bytes(), str(source), "exec")
        (extracted_root / version_file.name).write_text(latest_tag)

        if old_dir.exists():
            shutil.rmtree(old_dir)
        if APP_CODE_DIR.exists():
            APP_CODE_DIR.rename(old_dir)
            moved_old = True
        extracted_root.rename(APP_CODE_DIR)
        shutil.rmtree(old_dir, ignore_errors=True)
        say(f"Updated to {latest_tag}.")
        return APP_CODE_DIR
    except Exception as e:  # noqa: BLE001
        # If we already swapped the old code away, put it back.
        if moved_old and old_dir.exists() and not APP_CODE_DIR.exists():
            old_dir.rename(APP_CODE_DIR)
        say(f"Update skipped ({e}) — using current version.")
        return fallback
    finally:
        tmp_zip.unlink(missing_ok=True)
        shutil.rmtree(stage_dir, ignore_errors=True)


def sync_requirements(code_dir: Path, vp: Path, say=log):
    """Re-run pip install only if requirements.txt changed after an OTA update."""
    req_file = code_dir / "requirements.txt"
    if not req_file.exists() or not MARKER.exists():
        return
    try:
        info = json.loads(MARKER.read_text())
        if not isinstance(info, dict):
            info = {}
    except Exception:  # noqa: BLE001
        info = {}
    req_hash = hashlib.sha256(req_file.read_bytes()).hexdigest()
    if info.get("req_hash") == req_hash:
        return
    say("Updating libraries for new version…")
    r = subprocess.run([str(vp), "-m", "pip", "install", "-r", str(req_file)], env=child_env())
    if r.returncode == 0:
        info["req_hash"] = req_hash
        MARKER.write_text(json.dumps(info, indent=2))
