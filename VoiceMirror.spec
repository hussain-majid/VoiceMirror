# PyInstaller spec for VoiceMirror — builds a double-clickable app.
#   pip install pyinstaller
#   pyinstaller VoiceMirror.spec
# Output: dist/VoiceMirror / dist/VoiceMirror.exe
# First run of the built app still downloads models (~2 GB) from the GUI.
block_cipher = None

a = Analysis(
    ["launch.py"],
    pathex=[],
    binaries=[],
    datas=[("characters.py", "."), ("scripts", "scripts")],
    hiddenimports=["voice_mirror.app", "voice_mirror.transcribe", "voice_mirror.tts_rvc"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VoiceMirror",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # no terminal window — GUI only
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.zipfiles, a.datas, strip=False, upx=True, name="VoiceMirror")
