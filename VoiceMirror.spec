# PyInstaller spec for VoiceMirror — ONE single running file, no zip.
#   pip install pyinstaller
#   pyinstaller VoiceMirror.spec
# Output (single file, no folder):
#   Windows: dist/VoiceMirror.exe
#   macOS:   dist/VoiceMirror
#   Linux:   dist/VoiceMirror
#
# This bundles ONLY the launcher (stdlib + tkinter + our source).
# torch, whisper, Qwen, RVC are NOT bundled — the launcher downloads
# the right torch for THIS machine on first run (see
# voice_mirror/bootstrap.py). That is why the file is small (~30 MB)
# and each OS gets its own direct download, no zip to unzip.
import os
import sys

block_cipher = None

a = Analysis(
    ["launcher.py"],
    pathex=[],
    binaries=[],
    datas=[("voice_mirror", "voice_mirror"),
           ("characters.py", "."),
           ("install.py", "."),
           ("download_assets.py", "."),
           ("requirements.txt", "."),
           ("version.txt", "."),
           ("assets/brand", "assets/brand"),
           ("assets/characters", "assets/characters"),
           ("assets/fonts", "assets/fonts"),
           ("assets/icons", "assets/icons"),
           ("scripts", "scripts")],
    hiddenimports=["voice_mirror.bootstrap", "download_assets", "characters"],
    hookspath=[],
    runtime_hooks=[],
    excludes=["PySide6", "torch", "faster_whisper", "librosa", "soundfile",
              "infer_rvc_python", "qwen_tts", "numpy", "scipy",
              "transformers", "huggingface_hub"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VoiceMirror",
    codesign_identity=os.environ.get("VOICEMIRROR_SIGN_ID") if sys.platform == "darwin" else None,
    icon="assets/brand/voicemirror.ico" if sys.platform == "win32" else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # no terminal window — GUI only
    disable_windowed_traceback=False,
)
