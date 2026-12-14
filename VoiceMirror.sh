#!/usr/bin/env bash
# VoiceMirror — double-click / run this file.
# First run: checks your machine, downloads GPU torch if you have an
# NVIDIA GPU, CPU torch if not, then opens the app.
cd "$(dirname "$0")"
python3 install.py || python install.py
