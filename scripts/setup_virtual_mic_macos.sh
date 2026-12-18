#!/usr/bin/env bash
# Invoked by Settings. Never reinstall a working driver just to add SoX.
set -eu
export PATH="${PATH}:/opt/homebrew/bin:/usr/local/bin"
require_brew() {
    if ! command -v brew >/dev/null; then
        echo "Install Homebrew from https://brew.sh and retry setup." >&2
        exit 1
    fi
}
if ! command -v sox >/dev/null; then
    require_brew
    brew install sox
fi
sox --version
if [[ ${1:-} == --sox-only ]]; then
    exit 0
fi
require_brew
if ! brew list --cask blackhole-2ch >/dev/null 2>&1; then
    brew install --cask blackhole-2ch || {
        echo "Run brew install --cask blackhole-2ch in Terminal to approve installation, then restart." >&2
        exit 1
    }
fi
echo "Restart your Mac if BlackHole is not visible. Select BlackHole 2ch as the microphone in your call."
