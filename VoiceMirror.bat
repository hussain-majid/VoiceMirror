@echo off
REM VoiceMirror — double-click this file.
REM First run: checks your PC, downloads GPU torch if you have an NVIDIA
REM GPU, CPU torch if not, then opens the app. Later runs just open it.
cd /d %~dp0
python install.py
if errorlevel 1 (
  echo.
  echo Install failed. Make sure Python 3.12 is installed and ticked "Add to PATH".
  pause
)
