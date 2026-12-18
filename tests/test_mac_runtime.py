"""Mac setup regression tests. Device and process boundaries are simulated."""

import os
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools.package_mac_app import package
from voice_mirror import bootstrap as b
from voice_mirror import studio


class MacRuntimeTests(unittest.TestCase):
    def test_finder_app_contains_its_declared_icon_executable_and_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dist").mkdir()
            (root / "assets/brand").mkdir(parents=True)
            (root / "assets/brand/voicemirror.icns").write_bytes(b"icon")
            (root / "version.txt").write_text("v1.2.3\n")
            launcher = root / "dist/VoiceMirror"
            launcher.write_bytes(b"program")
            launcher.chmod(0o755)
            package(root)
            contents = root / "dist/VoiceMirror.app/Contents"
            info = plistlib.loads((contents / "Info.plist").read_bytes())
            self.assertEqual(info["CFBundleVersion"], "1.2.3")
            self.assertTrue(info["NSMicrophoneUsageDescription"])
            self.assertEqual((contents / "Resources" / info["CFBundleIconFile"]).read_bytes(), b"icon")
            binary = contents / "MacOS" / info["CFBundleExecutable"]
            self.assertEqual(binary.read_bytes(), b"program")
            self.assertTrue(os.access(binary, os.X_OK))

    def test_finder_path_is_extended_once_and_respects_existing_tools(self):
        with (
            patch.dict(os.environ, {"PATH": "/custom/bin:/usr/bin"}),
            patch.object(b, "current_os", return_value="Darwin"),
            patch.object(b, "runtime_ready", return_value=True),
            patch.object(b, "in_runtime", return_value=True),
        ):
            b.ensure_runtime()
            b.ensure_runtime()
            paths = os.environ["PATH"].split(os.pathsep)
            self.assertEqual(paths[:2], ["/custom/bin", "/usr/bin"])
            self.assertEqual(paths.count("/opt/homebrew/bin"), 1)
            self.assertIn("/usr/local/bin", paths)

    def test_mac_installs_matched_wheels_once_from_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            venv = Path(tmp) / ".venv"
            with (
                patch.object(b, "VENV_DIR", venv),
                patch.object(b, "MARKER", venv / "marker.json"),
                patch.object(b, "current_os", return_value="Darwin"),
                patch.object(b.subprocess, "run", return_value=Mock(returncode=0)) as run,
            ):
                self.assertTrue(b.install_runtime(False, "python3.12"))
                commands = [call.args[0] for call in run.call_args_list]
                self.assertFalse(any("torch" in args for args in commands))
                self.assertEqual(commands[-1][-2:], ["-r", str(b.BUNDLE_DIR / "requirements.txt")])
                b.sync_requirements(b.BUNDLE_DIR, b.venv_python())
                self.assertEqual(run.call_count, len(commands))

    def test_mac_reports_missing_sox_and_recovers_after_setup(self):
        audio = Mock()
        audio.query_devices.return_value = [{"name": "USB", "max_input_channels": 1}]
        audio.default.device = [0, 1]
        with (
            patch.dict("sys.modules", {"sounddevice": audio}),
            patch.object(studio, "current_os", return_value="Darwin"),
            patch.object(studio, "route_ready", return_value=True),
            patch.object(studio, "output_name", return_value="BlackHole 2ch"),
            patch.object(studio.shutil, "which", side_effect=[None, "/opt/homebrew/bin/sox"]),
            patch.object(
                studio.subprocess,
                "run",
                return_value=subprocess.CompletedProcess([], 0, stdout="SoX installed", stderr=""),
            ) as run,
        ):
            inputs, _, error, ready, _ = studio.devices()
            self.assertEqual(inputs, [(0, "USB")])
            self.assertFalse(ready)
            self.assertIn("brew install sox", error)
            self.assertEqual(studio.setup_route(), "SoX installed")
            self.assertEqual(run.call_args.args[0][-1], "--sox-only")
            self.assertTrue(studio.devices()[3])
