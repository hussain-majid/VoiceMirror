#!/usr/bin/env bash
# Clove Voice launcher. Usage:
#   ./run.sh --install   # create .venv + install deps (once)
#   ./run.sh             # start the app
#
# Fix for 2026-12-14: the first version used the system python3 (3.14 on
# this PC) and the old cu121 torch index, which has no torch for 3.14 —
# so install aborted before requirements.txt was ever installed.
# This version prefers python3.12 / 3.11 / 3.10 if present, tries a newer
# CUDA torch index, falls back to PyPI torch, and never lets a torch
# failure stop the rest of the install.
cd "$(dirname "$0")"

# Pick a Python that torch / qwen-tts / RVC actually support.
pick_python() {
  for v in python3.12 python3.11 python3.10 python3; do
    if command -v "$v" >/dev/null 2>&1; then
      echo "$v"
      return
    fi
  done
  echo python3
}

if [ "$1" = "--install" ]; then
  set -e
  PY="$(pick_python)"
  echo "Using Python: $PY ($($PY --version))"
  if [ -d .venv ]; then
    echo "Removing old .venv (it was built with the wrong Python)..."
    rm -rf .venv
  fi
  "$PY" -m venv .venv
  .venv/bin/pip install -U pip

  # Torch: try CUDA 12.8 first on NVIDIA, then plain PyPI torch.
  # Do NOT abort the whole install if torch fails — requirements still need installing.
  set +e
  if command -v nvidia-smi >/dev/null 2>&1; then
    echo "NVIDIA GPU found — trying CUDA torch (cu128)..."
    .venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cu128
    if [ $? -ne 0 ]; then
      echo "cu128 torch failed, trying plain PyPI torch..."
      .venv/bin/pip install torch
    fi
  else
    echo "No NVIDIA GPU detected — installing CPU torch from PyPI..."
    .venv/bin/pip install torch
  fi
  set -e

  .venv/bin/pip install -r requirements.txt
  echo ""
  echo "Installed. Check torch with: .venv/bin/python -c \"import torch; print(torch.__version__, torch.cuda.is_available())\""
  echo "Next: .venv/bin/python download_assets.py"
  echo "Then: ./setup_virtual_mic.sh  (if not already done — yours already worked)"
  echo "Then: ./run.sh"
  exit 0
fi

if [ -d .venv ]; then
  .venv/bin/python -m clove_voice.app
else
  echo "No .venv found. Run ./run.sh --install first."
  exit 1
fi
