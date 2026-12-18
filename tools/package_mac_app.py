"""Wrap the existing macOS launcher in a Finder bundle with its own identity."""

import plistlib
import shutil
from pathlib import Path


def package(root):
    dist = root / "dist"
    contents = dist / "VoiceMirror.app" / "Contents"
    (contents / "MacOS").mkdir(parents=True, exist_ok=True)
    (contents / "Resources").mkdir(exist_ok=True)
    shutil.copy2(dist / "VoiceMirror", contents / "MacOS/VoiceMirror")
    shutil.copy2(root / "assets/brand/voicemirror.icns", contents / "Resources/VoiceMirror.icns")
    version = (root / "version.txt").read_text().strip().removeprefix("v")
    metadata = {
        "CFBundleDisplayName": "VoiceMirror",
        "CFBundleName": "VoiceMirror",
        "CFBundleIdentifier": "io.github.hussain-majid.VoiceMirror",
        "CFBundleExecutable": "VoiceMirror",
        "CFBundleIconFile": "VoiceMirror.icns",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "VoiceMirror converts speech from your selected microphone.",
        # The separate Qt studio owns the live Dock tile after setup.
        "LSUIElement": True,
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(metadata))


if __name__ == "__main__":
    package(Path(__file__).resolve().parents[1])
