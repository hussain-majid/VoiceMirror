#!/usr/bin/env bash
# VoiceMirror launcher. Usage:
#   ./run.sh --install   # create .venv + install deps (once)
#   ./run.sh             # start the app
#
# Python 3.14 does NOT work: infer-rvc-python needs faiss-cpu==1.10.0,
# which has no wheel for 3.14, so pip fails with ResolutionImpossible
# and nothing (librosa/numpy) ever installs. Python 3.12 is required.
# This script finds 3.12/3.11/3.10, or tries to install 3.12 via apt.
cd "$(dirname "$0")"

pick_python() {
  for v in python3.12 python3.11 python3.10; do
    if command -v "$v" >/dev/null 2>&1; then
      echo "$v"
      return
    fi
  done
  echo ""
}

ensure_python() {
  local PY
  PY="$(pick_python)"
  if [ -n "$PY" ]; then echo "$PY"; return 0; fi
  echo "Python 3.12/3.11/3.10 not found - trying to install Python 3.12..." >&2
  if command -v sudo >/dev/null 2>&1; then
    sudo apt update && sudo apt install -y python3.12 python3.12-venv python3.12-dev 2>/dev/null || true
    PY="$(pick_python)"
    if [ -n "$PY" ]; then echo "$PY"; return 0; fi
    echo "apt had no python3.12 - trying the deadsnakes PPA..." >&2
    sudo apt install -y software-properties-common 2>/dev/null || true
    sudo add-apt-repository -y ppa:deadsnakes/ppa 2>/dev/null || true
    sudo apt update && sudo apt install -y python3.12 python3.12-venv python3.12-dev 2>/dev/null || true
    PY="$(pick_python)"
    if [ -n "$PY" ]; then echo "$PY"; return 0; fi
  fi
  echo ""
  return 1
}

if [ "$1" = "--install" ]; then
  # Smart install: bootstrap.py checks for an NVIDIA GPU and installs
  # CUDA torch if you have one, CPU torch if not. See install.py.
  PY="$(ensure_python)"
  if [ -z "$PY" ]; then echo "ERROR: could not get Python 3.12. Install it manually, then re-run ./run.sh --install"; exit 1; fi
  "$PY" install.py --install
  echo ""
  echo "Installed. Check torch with: .venv/bin/python -c \"import torch; print(torch.__version__, torch.cuda.is_available())\""
  echo "Next: .venv/bin/python download_assets.py --agent clove"
  echo "Then: ./run.sh"
  exit 0
fi

if [ -d .venv ]; then
  .venv/bin/python -m voice_mirror.app
else
  echo "No .venv found. Run ./run.sh --install first."
  exit 1
fi
