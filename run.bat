@echo off
REM VoiceMirror — Windows launcher
REM   run.bat --install   (once)
REM   run.bat             (start the app)
cd /d %~dp0
if "%1"=="--install" (
  python install.py --install
  echo Installed. Next: .venv\Scripts\python download_assets.py --agent clove
  exit /b 0
)
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python -m voice_mirror.app
) else (
  echo No .venv found. Run run.bat --install first.
  exit /b 1
)
