import io
import json
import os
import queue
import sys
import tempfile
import tkinter as tk
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from voice_mirror import bootstrap as b
from voice_mirror.app import App


class ReleaseTests(unittest.TestCase):
    def _patch_context(self, context):
        self.addCleanup(context.stop)
        return context.start()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.cache = base / "app"
        self.cache.mkdir()
        (self.cache / "install.py").touch()
        self.marker = self.cache / ".voicemirror-version"
        self.marker.write_text("v0.2.1")
        (base / "version.txt").write_text("v0.2.0")
        self.base = base
        self._patch_context(patch.multiple(b, BUNDLE_DIR=base, APP_DATA_DIR=base, APP_CODE_DIR=self.cache))
        self._patch_context(patch.object(sys, "frozen", True, create=True))
        self.open = self._patch_context(patch.object(b.urllib.request, "urlopen"))

    def stage(self, version="v0.2.2"):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            for name in ["install.py", "voice_mirror/bootstrap.py", "voice_mirror/app.py",
                         "requirements.txt"]:
                z.writestr("release/" + name, "")
            z.writestr("release/version.txt", version)
        stream.seek(0)
        self.open.side_effect = [io.BytesIO(json.dumps({"tag_name": "v0.2.2"}).encode()), stream]

    def test_install(self):
        self.stage()
        self.assertEqual(b.sync_latest_code(), self.cache)
        self.assertEqual(self.marker.read_text(), "v0.2.2")

    def test_offline(self):
        self.open.side_effect = OSError()
        self.assertEqual(b.sync_latest_code(), self.cache)
        self.marker.write_text("v0.1.16")
        self.assertEqual(b.sync_latest_code(), self.base)

    def test_version_mismatch(self):
        self.stage("v0.1.16")
        self.assertEqual(b.sync_latest_code(), self.cache)
        self.assertEqual(self.marker.read_text(), "v0.2.1")

    def test_restore_after_failed_move(self):
        self.stage()
        rename = Path.rename
        def move(src, dest):
            if src.name == "release":
                raise OSError("disk error")
            return rename(src, dest)
        with patch.object(Path, "rename", move):
            self.assertEqual(b.sync_latest_code(), self.cache)
        self.assertEqual(self.marker.read_text(), "v0.2.1")


class StudioTests(unittest.TestCase):
    def test_typed_line(self):
        app = App.__new__(App)
        app.entry = Mock()
        app.entry.get.return_value = "  hello  "
        app.busy = False
        app.files = app.route = True
        app.submit = Mock()
        app.send_text()
        app.submit.assert_called_once_with("text", "hello")

    def test_worker_sends_text_without_transcribing(self):
        app = App.__new__(App)
        app.session = 2
        voice, transcriber = Mock(), Mock()
        voice.speak.return_value = (Path("line.wav"), 24000)
        app.models = ("clove", transcriber, voice)
        app.jobs, app.events = Mock(), queue.Queue()
        app.jobs.get.side_effect = [("text", "clove", 2, "hello"), StopIteration]
        with patch("voice_mirror.app.play_to_virtual_mic") as play, self.assertRaises(StopIteration):
            app.worker()
        transcriber.transcribe_to_english.assert_not_called()
        play.assert_called_once_with(Path("line.wav"))

    @unittest.skipUnless(os.environ.get("DISPLAY"), "needs an X display")
    def test_window(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        with patch.object(App, "scan"), patch.object(App, "worker"):
            app = App(root)
            root.update()
            app.toggle_panel()
            app.animate()
            root.update()
            self.assertFalse(app.panel.winfo_ismapped())
            self.assertTrue(app.start.winfo_ismapped())
            app.escape()
            root.update()
            self.assertTrue(app.panel.winfo_ismapped())
