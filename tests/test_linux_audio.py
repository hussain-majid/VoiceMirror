"""Run with python3 -m unittest discover -s tests on a Linux desktop or CI."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy  # Load before patching sys.modules for simulated audio devices.

from voice_mirror import bootstrap, virtual_mic
from voice_mirror.app import App


class RuntimeTests(unittest.TestCase):
    def test_symlinked_python_is_not_the_active_venv(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp)
            (env / "bin").mkdir()
            (env / "bin/python").symlink_to(sys.executable)
            with patch.object(bootstrap, "VENV_DIR", env):
                self.assertFalse(bootstrap.in_runtime())
                with patch.object(sys, "prefix", tmp):
                    self.assertTrue(bootstrap.in_runtime())

    def test_cpu_fallback_does_not_reinstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker"
            marker.write_text('{"requested_gpu": true, "gpu": false}')
            with patch.object(bootstrap, "MARKER", marker), \
                 patch.object(bootstrap, "venv_python", return_value=Path(sys.executable)), \
                 patch.object(subprocess, "run", return_value=Mock(returncode=0)):
                self.assertTrue(bootstrap.runtime_ready(True))


class InputTests(unittest.TestCase):
    def setUp(self):
        self.sd = Mock()
        modules = patch.dict(sys.modules, sounddevice=self.sd)
        modules.start()
        self.addCleanup(modules.stop)
        from voice_mirror.audio_in import MicListener
        self.listener = MicListener(Mock(), device=7)

    def test_selected_device(self):
        self.listener.start()
        self.listener.stop()
        self.assertEqual(self.sd.InputStream.call_args.kwargs["device"], 7)
        self.sd.InputStream.return_value.close.assert_called_once()

    def test_failed_open_leaves_no_thread(self):
        self.sd.InputStream.return_value.start.side_effect = OSError("busy")
        with self.assertRaises(OSError):
            self.listener.start()
        self.assertIsNone(self.listener._thread)
        self.sd.InputStream.return_value.close.assert_called_once()

    def test_stop_discards_late_audio(self):
        app = App.__new__(App)
        app.session, app.agent = 0, "clove"
        app.input, app.jobs, app.status, app.say = Mock(), Mock(), Mock(), Mock()
        app.inputs = [(7, "USB")]
        app.input.current.return_value = 0
        app.guide = Mock()
        app.start_input()
        callback = app.mic.on_sentence
        app.toggle()
        callback("late")
        self.assertNotEqual(app.session, app.jobs.put.call_args.args[0][2])


@patch.object(virtual_mic, "current_os", return_value="Linux")
class RouteTests(unittest.TestCase):
    def test_direct_pulse_playback(self, _):
        with patch.object(subprocess, "run", return_value=Mock(returncode=0)) as run:
            virtual_mic.play_to_virtual_mic(Path("test clip.wav"))
            self.assertEqual(run.call_args.args[0],
                             ["paplay", "--device=CloveVoiceSink", "test clip.wav"])

    def test_monitor_alone_is_not_ready(self, _):
        with patch("shutil.which", return_value="paplay"), patch.object(
            subprocess, "run", side_effect=[Mock(stdout="1 CloveVoiceSink"),
                                           Mock(stdout="2 CloveVoiceSink.monitor")]):
            self.assertFalse(virtual_mic.route_ready())

    def test_setup_twice_and_module_failure(self, _):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("paplay", "pactl"):
                tool = Path(tmp) / name
                tool.write_text("""#!/bin/sh
case "$1" in
  info) exit 0 ;;
  list) cat "$3" ;;
  load-module)
    [ -z "$FAIL" ] || exit 1
    echo "$2" >> loaded
    case "$2" in
      module-null-sink) echo '1 CloveVoiceSink' > sinks ;;
      module-remap-source) echo '2 CloveVoiceMic' > sources ;;
    esac ;;
esac
""")
                tool.chmod(0o755)
            for kind in ("sources", "sinks"):
                (Path(tmp) / kind).touch()
            script = Path(__file__).resolve().parents[1] / "scripts/setup_virtual_mic_linux.sh"
            def setup(fail=""):
                return subprocess.run(["bash", str(script)], cwd=tmp, capture_output=True,
                                      env=dict(os.environ, FAIL=fail, PATH=tmp+":"+os.environ["PATH"]))
            self.assertNotEqual(setup("yes").returncode, 0)
            self.assertEqual(setup().returncode, 0)
            self.assertEqual(setup().returncode, 0)
            self.assertEqual(len((Path(tmp) / "loaded").read_text().splitlines()), 2)
