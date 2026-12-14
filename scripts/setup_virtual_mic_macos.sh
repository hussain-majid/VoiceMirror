#!/usr/bin/env bash
# VoiceMirror — macOS virtual microphone setup (BlackHole 2ch).
# Requires Homebrew: https://brew.sh
set -e
command -v brew >/dev/null || { echo "Homebrew not found — install it from https://brew.sh first"; exit 1; }
brew install blackhole-2ch || brew reinstall blackhole-2ch
echo "Done. BlackHole 2ch installed."
echo "In VoiceMirror, audio goes to: BlackHole 2ch"
echo "In Zoom / Discord, pick microphone: BlackHole 2ch"
echo ""
echo "Tip: to hear yourself too, open Audio MIDI Setup > + > Multi-Output Device,"
echo "tick BlackHole 2ch and your headphones, and use that as your output."
