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
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QFontMetrics, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from voice_mirror.app import App, theme
from voice_mirror.studio import Studio, inventory
from voice_mirror.visuals import DAY, GRAPHITE, apply_palette, compose, font, keyboard_focus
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
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(Path(directory.name) / "prefs.ini")
        self.addCleanup(self.reset_palette)
        self.window = self.make_window()
        self.addCleanup(self.window.close)
        self.window.inventory(({"clove", "cypher"}, {"cypher"}))
        self.window.apply_devices(([(7, "USB")], 7, "", True, "CloveVoiceMic"))
        self.window.refresh_controls()

    def reset_palette(self):
        if self.qt.palette().window().color().name() != GRAPHITE.bg:
            apply_palette(self.qt, GRAPHITE)

    def make_window(self):
        prefs = QSettings(self.path, QSettings.Format.IniFormat)
        with (
            patch("voice_mirror.app.QSettings", return_value=prefs),
            patch.object(Studio, "worker", lambda self: None),
            patch.object(App, "scan", lambda self: None),
        ):
            return App()

    def test_logo_is_present_in_both_modes_and_compact(self):
        app = self.show_studio()
        self.assertFalse(app.windowIcon().pixmap(32, 32).isNull())
        dark = app.mark.pixmap().toImage()
        self.assertFalse(dark.isNull())
        app.day_mode.click()
        self.qt.processEvents()
        light = app.mark.pixmap().toImage()
        self.assertNotEqual(light, dark)
        self.assertEqual(light.size(), dark.size())
        app.toggle_panel()
        self.qt.processEvents()
        self.assertTrue(app.compact_mark.isVisible())
        self.assertFalse(app.compact_mark.pixmap().isNull())

    def test_portrait_grade_softens_bright_colors_and_preserves_alpha(self):
        source = QImage(208, 208, QImage.Format.Format_ARGB32)
        source.fill(QColor(0, 255, 255, 128))
        source.setPixelColor(0, 28, QColor(0, 0, 0, 0))
        crop = compose(source, 208, 1, 28)
        sample = crop.pixelColor(20, 20)
        self.assertLess(sample.saturation(), 200)
        self.assertEqual(sample.alpha(), 128)
        self.assertEqual(crop.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(source.pixelColor(20, 20).saturation(), 255)

    def test_day_mode_survives_restart_and_can_be_disabled(self):
        app = self.show_studio()
        self.assertFalse(app.day_mode.isChecked())
        app.navigate(2)
        app.day_mode.click()
        app.prefs.sync()
        app.close()
        self.reset_palette()
        reopened = self.make_window()
        self.addCleanup(reopened.close)
        self.assertTrue(reopened.day_mode.isChecked())
        self.assertEqual(self.qt.palette().window().color().name(), DAY.bg.lower())
        reopened.day_mode.click()
        self.assertFalse(reopened.prefs.value("dayMode", True, type=bool))
        self.assertEqual(self.qt.palette().window().color().name(), GRAPHITE.bg)

    def test_day_mode_preserves_audio_and_reuses_cached_art(self):
        app = self.show_studio(840, 660)
        app.listening = True
        app.pitch.setValue(3)
        app.entry.setText("Draft")
        app.refresh_controls()
        tile = app.roster.tiles[app.agent]
        original = tile.grab().toImage()
        cached = app.portraits.cache[app.agent][208]
        session = app.engine.session
        app.navigate(2)
        with patch.object(app.portraits, "load") as load:
            app.day_mode.click()
            self.qt.processEvents()
            load.assert_not_called()
        self.assertEqual(app.page, 2)
        self.assertTrue(app.listening)
        self.assertEqual(app.engine.session, session)
        self.assertTrue(app.engine.jobs.empty())
        self.assertEqual(app.pitch.value(), 3)
        self.assertEqual(app.entry.text(), "Draft")
        self.assertEqual(app.input.currentData(), 7)
        self.assertIs(app.portraits.cache[app.agent][208], cached)
        app.navigate(0)
        self.qt.processEvents()
        light = tile.grab().toImage()
        self.assertNotEqual(original, light)
        self.assertEqual(light.pixelColor(0, 0).name(), DAY.bg.lower())
        app.day_mode.click()
        self.assertEqual(original, tile.grab().toImage())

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

    def show_studio(self, width=1152, height=770):
        app = self.window
        app.resize(width, height)
        app.show()
        app.portraits.pool.waitForDone()
        self.qt.processEvents()
        self.addCleanup(self.qt.setProperty, "reduceMotion", self.qt.property("reduceMotion"))
        self.qt.setProperty("reduceMotion", False)
        return app

    def test_installed_background_and_dock_stay_stable(self):
        app = self.show_studio(1536, 770)
        roster = app.roster
        roster.filter.setCurrentIndex(1)
        self.qt.processEvents()
        dock = app.dock.geometry()
        for page in (1, 0):
            app.navigate(page)
            motion = app.reveal.motion
            motion.setCurrentTime(motion.duration())
            self.qt.processEvents()
            self.assertEqual(dock, app.dock.geometry())
            self.assertEqual(roster.scroll.verticalScrollBar().maximum(), 0)
            body = roster.scroll.widget()
            image = body.grab().toImage()
            self.assertEqual(image.pixelColor(image.width() - 10, 30).name(), GRAPHITE.bg)
            self.assertEqual(roster.tiles["cypher"].x() - roster.tiles["clove"].width(), 12)

    def test_reversing_navigation_and_reduced_motion(self):
        app = self.show_studio()
        app.navigate(1)
        motion = app.reveal.motion
        motion.setCurrentTime(45)
        halfway = app.reveal.height()
        self.assertTrue(0 < halfway < app.main_panel.height())
        app.navigate(0)
        self.assertEqual(app.reveal.height(), halfway)
        app.navigate(2)
        self.qt.setProperty("reduceMotion", True)
        app.navigate(0)
        self.qt.processEvents()
        self.assertEqual(app.pages.currentWidget().y(), 0)
        self.assertEqual(app.reveal.height(), app.main_panel.height() + 16)
        self.assertEqual(app.main_panel.y(), 0)
        app.navigate(1)
        self.assertEqual(app.reveal.height(), 0)
        self.assertTrue(app.main_panel.isHidden())

    def test_settings_fits_at_recorded_size(self):
        app = self.show_studio(1536, 770)
        app.navigate(2)
        app.arrival.setCurrentTime(app.arrival.duration())
        self.qt.processEvents()
        self.assertEqual(app.pages.currentWidget().verticalScrollBar().maximum(), 0)
        self.assertGreaterEqual(app.log.height(), 100)
        self.assertEqual(app.pages.currentWidget().y(), 0)

    def test_voice_names_fit_after_resizing_library(self):
        app = self.show_studio(1536, 770)
        self.qt.setProperty("reduceMotion", True)
        app.navigate(1)
        app.resize(840, 660)
        self.qt.processEvents()
        tile_metrics = QFontMetrics(font(16, 600))
        for slug, tile in app.roster.tiles.items():
            with self.subTest(slug=slug):
                app.select(slug)
                self.qt.processEvents()
                self.assertLessEqual(tile_metrics.horizontalAdvance(tile.text()), tile.width() - 52)
                self.assertLessEqual(app.name.fontMetrics().horizontalAdvance(tile.text()), app.name.width())
                self.assertTrue(app.main_panel.rect().contains(app.tuning.geometry()))
                self.assertLessEqual(app.style_text.width(), max(202, app.stage.width() - 310))

    def test_duplicate_microphones_keep_distinct_ids_and_preserve_selection(self):
        app = self.window
        app.apply_devices(([(7, "USB"), (9, "USB")], 9, "", True, "BlackHole 2ch"))
        self.assertEqual(app.input.itemText(0), "[7] USB")
        self.assertEqual(app.input.itemText(1), "[9] USB")
        self.assertEqual(app.input.currentData(), 7)
        app.input.setCurrentIndex(1)
        app.apply_devices(([(9, "USB"), (5, "MacBook Microphone")], 5, "", True, "BlackHole 2ch"))
        self.assertEqual(app.input.currentData(), 9)
        self.assertEqual(app.input.currentText(), "USB")
        self.assertEqual(app.input.itemText(1), "MacBook Microphone")

    def test_audio_controls_align_and_meter_readout_is_throttled(self):
        app = self.show_studio(840, 660)
        controls = [app.input, app.output, app.mute, app.start]
        bounds = [control.geometry() for control in controls]
        self.assertEqual(len({rect.bottom() for rect in bounds}), 1)
        meter = app.input_meter
        meter.last = 0
        with patch("voice_mirror.visuals.time.monotonic", side_effect=[1, 1.03, 1.3, 3]):
            meter.sample(0.1)
            self.assertEqual(meter.readout, "−20 dB")
            meter.sample(1)
            self.assertEqual(meter.readout, "−20 dB")
            meter.sample(1)
            self.assertEqual(meter.readout, "0 dB")
            meter.sample(0)
            self.assertEqual(meter.readout, "— dB")
        self.qt.processEvents()
        self.assertEqual(bounds, [control.geometry() for control in controls])

    def test_tab_focus_distinguishes_keyboard_from_pointer(self):
        app = self.show_studio()
        QTest.mouseClick(app.tabs[1], Qt.MouseButton.LeftButton)
        self.assertFalse(keyboard_focus(app.tabs[1]))
        QTest.keyClick(app.tabs[1], Qt.Key.Key_Tab)
        self.assertTrue(keyboard_focus(self.qt.focusWidget()))

    def test_cached_card_refreshes_on_selection_and_badge_change(self):
        app = self.show_studio()
        tile = app.roster.tiles["clove"]
        selected = tile.grab().toImage()
        self.assertEqual(tile.grab().toImage(), selected)
        tile.status(False, "Ready")
        ready = tile.grab().toImage()
        self.assertNotEqual(ready, selected)
        tile.status(False, "Loading")
        self.assertNotEqual(tile.grab().toImage(), ready)

    def test_bundled_portraits_match_registry(self):
        portraits = self.window.portraits
        self.assertEqual(set(portraits.metadata), set(BY_ID))
        portraits.pool.waitForDone()
        self.qt.processEvents()
        self.assertEqual(set(portraits.cache), set(BY_ID))
        for slug, sizes in portraits.cache.items():
            with self.subTest(slug=slug):
                size = sizes[208].deviceIndependentSize()
                self.assertAlmostEqual(size.width(), 208, delta=0.5)
                self.assertAlmostEqual(size.height(), 104, delta=0.5)

    def test_partial_and_unindexed_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("clove_ref_24k.wav", "clove_ref_text.txt", "clove.pth", "cypher.pth"):
                (root / name).write_bytes(b"test")
            with patch("voice_mirror.config.ASSETS_DIR", root):
                self.assertEqual(inventory(), ({"clove"}, set()))
