import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from voice_mirror import bootstrap as b
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from voice_mirror.app import App, theme
from voice_mirror.studio import Studio, inventory
from characters import BY_ID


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
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        theme(cls.qt)

    def setUp(self):
        with patch.object(Studio, "worker", lambda self: None), patch.object(App, "scan", lambda self: None):
            self.window = App()
        self.addCleanup(self.window.close)
        self.window.inventory(({"clove", "cypher"}, {"cypher"}))
        self.window.apply_devices(([(7, "USB")], 7, "", True, "CloveVoiceMic"))
        self.window.refresh_controls()

    def test_typed_line(self):
        self.window.entry.setText("  hello  ")
        self.window.send.click()
        self.assertEqual(self.window.engine.jobs.get_nowait(), ("text", "clove", 0, "hello"))

    def test_worker_sends_text_without_transcribing(self):
        engine = self.window.engine
        voice, transcriber = Mock(), Mock()
        voice.speak.return_value = (Path("line.wav"), 24000)
        engine.models = ("clove", transcriber, voice)
        self.window.pitch.setValue(3)
        engine.submit("text", "clove", "hello")
        engine.jobs.put(None)
        with patch("voice_mirror.studio.play_to_virtual_mic") as play:
            engine.worker()
        transcriber.transcribe_to_english.assert_not_called()
        voice.configure.assert_called_once_with(3, .66)
        play.assert_called_once_with(Path("line.wav"))

    def test_failed_voice_switch_keeps_the_previous_models(self):
        engine = self.window.engine
        voice, transcriber = Mock(), Mock()
        engine.models = ("clove", transcriber, voice)
        voice.select_voice.side_effect = [OSError("invalid reference"), None]
        with self.assertRaises(OSError):
            engine.ensure_models("cypher", 0)
        self.assertEqual(engine.models, ("clove", transcriber, voice))
        engine.ensure_models("cypher", 0)
        self.assertEqual(engine.models, ("cypher", transcriber, voice))

    def test_window(self):
        app = self.window
        app.show()
        self.qt.processEvents()
        app.toggle_panel()
        app.animate()
        self.qt.processEvents()
        self.assertFalse(app.pages.isVisible())
        self.assertTrue(app.start.isVisible())
        app.escape()
        self.qt.processEvents()
        self.assertTrue(app.pages.isVisible())

    def test_live_switch_invalidates_pending_speech_and_respects_mute(self):
        app = self.window
        app.listening = True
        app.engine.submit("sentence", "clove", "late")
        app.select("cypher")
        self.assertTrue(app.index.isEnabled())
        self.assertNotEqual(app.engine.jobs.get_nowait()[2], app.engine.session)
        self.assertEqual(app.engine.jobs.get_nowait(), ("start", "cypher", app.engine.session, 7))
        app.engine.events.put(("start", app.engine.session, None))
        app.poll()
        app.mute.click()
        self.assertTrue(app.muted)
        self.assertFalse(app.send.isEnabled())
        app.select("clove")
        self.assertFalse(app.listening)
        self.assertTrue(app.engine.jobs.empty())

    def test_library_and_short_layout(self):
        app = self.window
        app.resize(840, 660)
        app.show()
        self.qt.processEvents()
        app.roster.search.setText("KAY/O")
        app.roster.tiles["kayo"].click()
        self.qt.processEvents()
        self.assertEqual(app.name.text(), "KAY/O")
        self.assertTrue(app.download.isVisibleTo(app))
        self.assertTrue(app.main_panel.rect().contains(app.stage.geometry()))
        self.assertFalse(app.start.isEnabled())
        app.roster.filter.setCurrentIndex(1)
        self.assertTrue(app.roster.empty.isVisibleTo(app))

    def test_bundled_portraits_match_registry(self):
        portraits = self.window.portraits
        self.assertEqual(set(portraits.metadata), set(BY_ID))
        portraits.pool.waitForDone()
        self.qt.processEvents()
        self.assertEqual(set(portraits.cache), set(BY_ID))

    def test_partial_and_unindexed_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("clove_ref_24k.wav", "clove_ref_text.txt", "clove.pth", "cypher.pth"):
                (root / name).write_bytes(b"test")
            with patch("voice_mirror.config.ASSETS_DIR", root):
                self.assertEqual(inventory(), ({"clove"}, set()))
