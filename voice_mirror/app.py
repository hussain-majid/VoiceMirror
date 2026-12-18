"""VoiceMirror desktop. Qt owns the widgets. Studio owns capture and inference."""

import queue
import sys
import threading
import time

from PySide6.QtCore import QEvent, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QWidget,
)

from characters import BY_ID

from . import visuals
from .bootstrap import BUNDLE_DIR, GITHUB_REPO
from .config import AGENT, INDEX_INFLUENCE, PITCH_SHIFT, VIRTUAL_MIC
from .studio import Studio, check_update
from .virtual_mic import current_os
from .visuals import (
    Button,
    Meter,
    Portraits,
    Stage,
    Tile,
    animate,
    font,
    icon,
    label,
    layout,
    panel,
    theme,
    transition,
)

HINTS = {
    "Linux": "Use PipeWire or PulseAudio in your desktop session. Choose CloveVoiceMic in your call.",
    "Darwin": "Setup uses Homebrew for SoX and BlackHole. Choose BlackHole 2ch in your call.",
    "Windows": "Install VB-CABLE as administrator and restart Windows. Choose CABLE Output in your call, or Voicemeeter Output if using Voicemeeter.",
}

# Qt maps Ctrl to Command on macOS. Avoid Spotlight and Minimize.
LISTEN_KEY = "Ctrl+Shift+L" if sys.platform == "darwin" else "Ctrl+Space"
COMPACT_KEY = "Ctrl+Shift+M" if sys.platform == "darwin" else "Ctrl+M"


def shortcut_text(sequence):
    return QKeySequence(sequence).toString(QKeySequence.SequenceFormat.NativeText)


MESSAGES = {
    "start": "Preparing voice…",
    "download": "Downloading character files…",
    "test": "Preparing test audio…",
    "text": "Preparing your line…",
    "scan": "Checking audio devices…",
    "setup": "Setting up the virtual mic…",
}


class Roster(QWidget):
    def __init__(self, portraits, select):
        super().__init__()
        box = layout(self, gap=12)
        row = layout(horizontal=True, gap=8)
        self.title = label("Voices", 20, weight=600)
        row.addWidget(self.title)
        self.count = label("", 13, "muted")
        row.addWidget(self.count)
        row.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search voices")
        self.search.setAccessibleName("Search voices")
        self.search_icon = self.search.addAction(
            icon("search", visuals.colors.muted), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(196)
        row.addWidget(self.search)
        self.filter = QComboBox()
        self.filter.addItems(["All voices", "Installed", "Available"])
        self.filter.setAccessibleName("Filter voices")
        self.filter.setFixedWidth(136)
        row.addWidget(self.filter)
        box.addLayout(row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.scroll.setMinimumHeight(164)
        body = QWidget()
        # QScrollArea enables auto-fill on its child. Use the window palette
        # so gaps and unused rows are painted even with fractional scaling.
        body.setBackgroundRole(self.backgroundRole())
        self.grid = QGridLayout(body)
        self.grid.setContentsMargins(0, 0, 4, 4)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(body)
        box.addWidget(self.scroll)
        self.empty = label("No voices match. Clear your search or change the filter.", 14, "muted")
        self.tiles = {s: Tile(s, portraits, select) for s in BY_ID}
        self.ready = set()
        self.signature = None
        self.search.textChanged.connect(self.arrange)
        self.filter.currentIndexChanged.connect(self.arrange)
        self.scroll.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize and event.size().width() != event.oldSize().width():
            self.arrange()
        return super().eventFilter(obj, event)

    def arrange(self):
        width = self.scroll.viewport().width()
        columns = max(1, (width + 8) // 162)
        query = self.search.text().strip().casefold().replace("/", "")
        mode = self.filter.currentIndex()
        slugs = [
            s
            for s in sorted(BY_ID, key=lambda s: s not in self.ready)
            if query in s and (not mode or (s in self.ready) == (mode == 1))
        ]
        self.count.setText(str(len(slugs)))
        key = columns, tuple(slugs)
        if key == self.signature:
            return
        old = self.signature
        self.signature = key
        while self.grid.count():
            self.grid.takeAt(0).widget().hide()
        for i in range(max(columns, old[0] if old else 0)):
            self.grid.setColumnStretch(i, int(i < columns))
        for i, s in enumerate(slugs):
            tile = self.tiles[s]
            self.grid.addWidget(tile, i // columns, i % columns)
            tile.show()
        if not slugs:
            self.grid.addWidget(self.empty, 0, 0, 1, columns)
            self.empty.show()
        self.scroll.verticalScrollBar().setValue(0)


class PanelReveal(QWidget):
    """Clip the fixed-size controls while the shared roster moves between views."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        panel.setParent(self)
        self.fraction = 1.0
        self.motion = animate(self, self._frame)

    def _frame(self, fraction):
        self.fraction = fraction
        self.setFixedHeight(round((self.panel.height() + 16) * fraction))
        self.panel.setVisible(fraction > 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        h = self.panel.height()
        self.panel.setGeometry(0, self.height() - h - 16, self.width(), h)

    def expand(self, expanded, animated):
        self.motion.stop()
        target = float(expanded)
        if animated and target != self.fraction:
            transition(self.motion, self.fraction, target)
        else:
            self._frame(target)


class App(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("VoiceMirror")
        self.prefs = QSettings("VoiceMirror", "Studio")
        day = self.prefs.value("dayMode", False, type=bool)
        scheme = visuals.DAY if day else visuals.GRAPHITE
        if visuals.colors is not scheme:
            visuals.apply_palette(QApplication.instance(), scheme)
        self.engine = Studio()
        self.portraits = Portraits(self)
        self.agent = AGENT
        self.ready, self.indexed = set(), set()
        self.scanned = False
        self.route = self.compact = self.listening = self.muted = False
        self.busy = self.error = self.progress = ""
        self.output_name = VIRTUAL_MIC
        self.setMinimumSize(840, 660)
        screen = self.screen().availableGeometry()
        # Wayland can report the whole display, including the desktop panel.
        unreserved = screen == self.screen().geometry()
        reserve = 136 if unreserved and QApplication.platformName().startswith("wayland") else 70
        self.resize(min(1152, screen.width() - 60), min(832, screen.height() - reserve))
        self.body = layout(self, gap=0)
        self.short = None
        self.build_header()
        self.pages = QStackedWidget()
        self.body.addWidget(self.pages, 1)
        studio = QWidget()
        self.pages.addWidget(studio)
        studio_box = layout(studio, gap=0, padding=(28, 8, 28, 16))
        self.main_panel = QWidget()
        row = layout(self.main_panel, horizontal=True, gap=16)
        row.addWidget(self.build_stage(), 2)
        self.tuning = self.build_tuning()
        row.addWidget(self.tuning, 1)
        self.reveal = PanelReveal(self.main_panel)
        studio_box.addWidget(self.reveal)
        self.arrival = animate(self, self._offset_page)
        self.roster = Roster(self.portraits, self.select)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()
        studio_box.addWidget(self.roster, 1)
        self.build_settings()
        self.build_dock()
        self.update_icons()
        self.page = -1
        self.navigate(0)
        self.portraits.loaded.connect(self.receive_art)
        self.portraits.load(self.devicePixelRatioF(), self.agent)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(32)
        self.frames = QTimer(self)
        self.frames.setTimerType(Qt.TimerType.PreciseTimer)
        self.frames.timeout.connect(self.animate)
        self.frames.start(100)
        for key, action in (
            (COMPACT_KEY, self.toggle_panel),
            (LISTEN_KEY, self.start.click),
            ("Esc", self.escape),
            ("Ctrl+F", self.focus_search),
        ):
            QShortcut(key, self, activated=action)
        self.scan()

    def build_header(self):
        self.header = QWidget()
        row = layout(self.header, True, 4, (28, 12, 28, 12))
        self.mark = label("")
        row.addWidget(self.mark)
        row.addSpacing(4)
        row.addWidget(label("VoiceMirror", 20, "ink", 600))
        row.addSpacing(32)
        self.tabs = []
        for i, (name, glyph) in enumerate(
            [("Studio", "panels-top-left"), ("Library", "layout-grid"), ("Settings", "settings")]
        ):
            tab = Button(name, glyph, lambda checked=False, i=i: self.navigate(i), "quiet")
            tab.setFixedHeight(36)
            self.tabs.append(tab)
            row.addWidget(tab)
        row.addStretch()
        self.current = label("", 14, "secondary", 600)
        row.addWidget(self.current)
        row.addWidget(
            Button("Compact", "minimize-2", self.toggle_panel, "quiet", f"Compact • {shortcut_text(COMPACT_KEY)}")
        )
        self.body.addWidget(self.header)

    def build_stage(self):
        self.stage = Stage(self.portraits)
        box = layout(self.stage, gap=4, padding=(24, 24, 0, 24))
        status = layout(horizontal=True, gap=8)
        self.signal = label("")
        self.signal.setFixedSize(8, 8)
        status.addWidget(self.signal)
        self.badge = label("", 13, "secondary", 600)
        status.addWidget(self.badge)
        status.addStretch()
        box.addLayout(status)
        self.name = label("", 44, "ink", 600)
        box.addWidget(self.name)
        self.style_text = label("", 15, "secondary")
        self.style_text.setWordWrap(True)
        self.style_text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.stage.width_changed.connect(
            lambda width: self.style_text.setMaximumWidth(max(202, width - 310))
        )
        self.style_text.setFixedHeight(48)
        box.addWidget(self.style_text)
        box.addStretch()
        row = layout(horizontal=True, gap=8)
        self.test = Button(
            "Test voice",
            "play",
            lambda: self.submit("test"),
            tip="Send a test phrase to the virtual microphone",
        )
        self.download = Button(
            "Download voice", "download", lambda: self.submit("download"), "primary"
        )
        row.addWidget(self.test)
        row.addWidget(self.download)
        row.addStretch()
        box.addLayout(row)
        return self.stage

    def build_tuning(self):
        tuning = panel()
        tuning.setMinimumWidth(264)
        tuning.setFixedHeight(244)
        box = layout(tuning, gap=4, padding=(20, 16, 20, 16))
        heading = layout(horizontal=True)
        heading.addWidget(label("Voice tuning", 18, weight=600))
        heading.addStretch()
        heading.addWidget(Button("", "rotate-ccw", self.reset, "quiet", "Reset tuning"))
        box.addLayout(heading)
        box.addStretch()

        def slider(title, low, high, initial):
            row = layout(horizontal=True)
            row.addWidget(label(title))
            row.addStretch()
            value = label("", 14, "ink", 600)
            row.addWidget(value)
            box.addLayout(row)
            control = QSlider(Qt.Orientation.Horizontal)
            control.setAccessibleName(title)
            control.setRange(low, high)
            control.setValue(initial)
            control.valueChanged.connect(self.tune)
            box.addWidget(control)
            return control, value

        self.pitch, self.pitch_label = slider("Pitch", -12, 12, PITCH_SHIFT)
        box.addSpacing(8)
        self.index, self.index_label = slider(
            "Index influence", 0, 100, round(INDEX_INFLUENCE * 100)
        )
        box.addStretch()
        self.tune_note = label("", 13, "muted")
        box.addWidget(self.tune_note)
        return tuning

    def build_settings(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.pages.addWidget(scroll)
        content = QWidget()
        scroll.setWidget(content)
        box = layout(content, gap=12, padding=(28, 8, 28, 16))
        box.addWidget(label("Settings", 24, weight=600))
        device = panel()
        settings = layout(device, gap=8, padding=20)
        row = layout(horizontal=True)
        row.addWidget(label("Virtual mic", 18, weight=600))
        row.addStretch()
        self.refresh = Button("Refresh devices", "refresh-cw", self.scan)
        self.setup = Button("Set up virtual mic", "settings-2", lambda: self.submit("setup"))
        row.addWidget(self.refresh)
        row.addWidget(self.setup)
        settings.addLayout(row)
        hint = label(HINTS[current_os()], 14, "muted")
        hint.setWordWrap(True)
        settings.addWidget(hint)
        box.addWidget(device)
        self.reduce = QCheckBox("Reduce motion")
        self.reduce.setChecked(self.prefs.value("reduceMotion", False, type=bool))
        self.reduce.toggled.connect(self.reduce_motion)
        QApplication.instance().setProperty("reduceMotion", self.reduce.isChecked())
        self.day_mode = QCheckBox("Day mode")
        self.day_mode.setChecked(visuals.colors is visuals.DAY)
        self.day_mode.toggled.connect(self.change_day_mode)
        preferences = layout(horizontal=True, gap=20)
        preferences.addWidget(self.day_mode)
        preferences.addWidget(self.reduce)
        preferences.addStretch()
        self.reinstall = Button("", "download", lambda: self.submit("download"), "quiet")
        preferences.addWidget(self.reinstall)
        box.addLayout(preferences)
        row = layout(horizontal=True)
        version = (BUNDLE_DIR / "version.txt").read_text().strip()
        row.addWidget(label("Updates", 18, weight=600))
        row.addWidget(label(version, 13, "muted"))
        row.addStretch()
        row.addWidget(Button("Releases", "circle-arrow-down", self.releases, "quiet"))
        self.check = Button("Check for updates", "refresh-cw", self.check_updates)
        row.addWidget(self.check)
        box.addLayout(row)
        self.update_status = label(
            "The launcher checks for updates when it opens", 14, "muted"
        )
        self.update_status.setWordWrap(True)
        box.addWidget(self.update_status)
        row = layout(horizontal=True)
        row.addWidget(label("Session log", 18, weight=600))
        row.addStretch()
        box.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setAccessibleName("Session log")
        # Let the session log absorb height changes before scrolling Settings.
        self.log.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.log.setMinimumHeight(100)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        box.addWidget(self.log, 1)
        shortcuts = layout(horizontal=True, gap=8)
        for sequence, title in (
            (LISTEN_KEY, "Listen or stop"),
            (COMPACT_KEY, "Compact"),
            ("Ctrl+F", "Find a voice"),
            ("Esc", "Stop"),
        ):
            key = label(shortcut_text(sequence), 12, "keycap")
            shortcuts.addWidget(key)
            shortcuts.addWidget(label(title, 13, "muted"))
            shortcuts.addSpacing(8)
        shortcuts.addStretch()
        box.addLayout(shortcuts)

    def build_dock(self):
        dock = panel("dock")
        box = layout(dock, gap=12, padding=(28, 16, 28, 12))
        self.mini = QWidget()
        row = layout(self.mini, True, 8)
        self.compact_mark = label("")
        row.addWidget(self.compact_mark)
        self.quick = QComboBox()
        self.quick.setAccessibleName("Switch voice")
        self.quick.activated.connect(lambda: self.select(self.quick.currentData()))
        row.addWidget(self.quick, 1)
        row.addWidget(Button("Studio", "maximize-2", self.toggle_panel, "quiet"))
        self.mini.hide()
        box.addWidget(self.mini)
        row = layout(horizontal=True, gap=8)
        self.entry = QLineEdit()
        self.entry.setAccessibleName("English line for the virtual microphone")
        self.entry.setPlaceholderText("Type a line in English")
        self.entry.returnPressed.connect(self.send_text)
        row.addWidget(self.entry, 1)
        self.send = Button("Speak", "send-horizontal", self.send_text)
        row.addWidget(self.send)
        box.addLayout(row)
        devices = layout(horizontal=True, gap=16)
        left, right = layout(gap=8), layout(gap=8)
        self.input = QComboBox()
        self.input.setAccessibleName("Mic input")
        self.input.setPlaceholderText("Checking inputs…")
        self.input.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.input.setMinimumContentsLength(6)
        self.input.currentTextChanged.connect(self.input.setToolTip)

        def channel(column, title, *, output=False):
            heading = layout(horizontal=True, gap=12)
            heading.addWidget(label(title, 13, "secondary", 500))
            meter = Meter(output=output)
            meter.setAccessibleName(f"{title} level")
            heading.addWidget(meter, 1)
            column.addLayout(heading)
            return meter

        self.input_meter = channel(left, "Mic input")
        left.addWidget(self.input)
        devices.addLayout(left, 1)
        self.output_meter = channel(right, "Virtual mic", output=True)
        self.output = Button("", "settings-2", lambda: self.navigate(2), "device")
        self.output.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        right.addWidget(self.output)
        devices.addLayout(right, 1)
        self.mute = Button("Mute", "mic-off", self.toggle_mute)
        self.mute.setFixedWidth(112)
        self.start = Button("Start listening", "mic", self.toggle, "primary", shortcut_text(LISTEN_KEY))
        self.start.setFixedWidth(176)
        self.start.setFixedHeight(40)
        self.mute.setFixedHeight(40)
        devices.addWidget(self.mute, 0, Qt.AlignmentFlag.AlignBottom)
        devices.addWidget(self.start, 0, Qt.AlignmentFlag.AlignBottom)
        box.addLayout(devices)
        self.status = label("", 13, "muted")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(20)
        box.addWidget(self.status)
        self.dock = dock
        self.body.addWidget(dock)

    def navigate(self, page):
        if self.compact:
            self.toggle_panel()
        if self.page == page:
            return
        previous, self.page = self.page, page
        self.current.setVisible(page != 0)

        self.arrival.stop()
        self._offset_page(0)
        changing_view = previous != -1 and 2 in (previous, page)
        self.reveal.expand(page == 0, self.isVisible() and not changing_view)
        self.roster.title.setText("Voice library" if page == 1 else "Voices")
        self.pages.setCurrentIndex(int(page == 2))
        if changing_view and self.isVisible():
            transition(self.arrival, 8, 0)
        for i, button in enumerate(self.tabs):
            button.state(button.text(), button.glyph, "tab" if page == i else "quiet")

    def _offset_page(self, distance):
        self.pages.currentWidget().move(0, distance)

    def toggle_panel(self):
        self.compact = not self.compact
        if self.compact:
            self.previous_size = self.size()
        self.pages.setVisible(not self.compact)
        self.header.setVisible(not self.compact)
        self.mini.setVisible(self.compact)
        self.setMinimumSize(QSize(690, 240) if self.compact else QSize(840, 660))
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.compact)
        self.resize(QSize(780, 252) if self.compact else self.previous_size)
        self.show()

    def escape(self):
        if self.listening or self.busy in ("start", "test", "text"):
            self.stop()
        elif self.compact:
            self.toggle_panel()

    def focus_search(self):
        self.navigate(1)
        self.roster.search.setFocus()
        self.roster.search.selectAll()

    def update_icons(self):
        for widget, size in ((self.mark, 28), (self.compact_mark, 24)):
            widget.setPixmap(icon("mark", visuals.colors.ink, size).pixmap(QSize(size, size), 3.0))
        self.roster.search_icon.setIcon(icon("search", visuals.colors.muted))

    def change_day_mode(self, checked):
        self.prefs.setValue("dayMode", checked)
        visuals.apply_palette(QApplication.instance(), visuals.DAY if checked else visuals.GRAPHITE)
        self.update_icons()
        self.refresh_controls()

    def reduce_motion(self, checked):
        if checked:
            self.arrival.stop()
            self._offset_page(0)
            self.reveal.expand(self.page == 0, False)
        self.prefs.setValue("reduceMotion", checked)
        QApplication.instance().setProperty("reduceMotion", checked)

    def reset(self):
        self.pitch.setValue(PITCH_SHIFT)
        self.index.setValue(round(INDEX_INFLUENCE * 100))

    def tune(self):
        pitch = self.pitch.value()
        self.engine.tuning = pitch, self.index.value() / 100
        self.pitch_label.setText(f"{pitch:+d} st" if pitch else "0 st")
        enabled = self.agent in self.indexed
        self.index.setEnabled(enabled)
        self.index_label.setText(f"{self.index.value()}%" if enabled else "Off")
        note = "Applies to the next sentence"
        if not enabled:
            note = (
                "This voice has no index"
                if not BY_ID[self.agent][4]
                else "Download the index to enable"
            )
        self.tune_note.setText(note)

    def reload_art(self):
        self.portraits.load(self.devicePixelRatioF(), self.agent)

    def receive_art(self, slug, scale, sizes):
        if scale == self.portraits.scale:
            self.portraits.cache[slug] = sizes
            self.roster.tiles[slug].update()
            if slug == self.agent:
                self.stage.update()

    def event(self, event):
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, "portraits"):
            self.reload_art()
        return super().event(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        short = self.height() < 742 and not self.compact
        if self.short != short:
            self.short = short
            height = 188 if short else 244
            self.main_panel.setFixedHeight(height)
            self.reveal.expand(self.page == 0, False)
            self.stage.setFixedHeight(height)
            self.tuning.setFixedHeight(height)
            self.stage.layout().setContentsMargins(24, 12 if short else 24, 0, 12 if short else 24)
            self.stage.layout().setSpacing(0 if short else 4)
            self.name.setFont(font(36 if short else 44, 600))
            self.style_text.setFixedHeight(40 if short else 48)
            self.tuning.layout().setContentsMargins(20, 4 if short else 12, 20, 8 if short else 16)
            self.tuning.layout().setSpacing(2 if short else 4)
            pad = 8 if short else 12
            self.header.layout().setContentsMargins(28, pad, 28, pad)
            self.dock.layout().setSpacing(8 if short else 12)
            self.dock.layout().setContentsMargins(28, 8 if short else 16, 28, 8 if short else 12)
        QTimer.singleShot(0, self.fit_labels)

    def fit_labels(self):
        text = self.output_name if self.route else "Set up virtual mic"
        if self.busy == "scan":
            text = "Checking route…"
        self.output.setText(
            self.output.fontMetrics().elidedText(
                text, Qt.TextElideMode.ElideRight, max(62, self.output.width() - 56)
            )
        )
        self.output.setToolTip(f"Select {self.output_name} in your call. Open settings.")
        self.output.setAccessibleName(self.output.toolTip())

    def scan(self):
        self.submit("scan")

    def submit(self, kind, payload=None):
        if self.busy:
            return
        self.error = self.progress = ""
        self.busy = kind
        self.engine.submit(kind, self.agent, payload)
        self.refresh_controls()

    def select(self, slug):
        if self.busy in ("scan", "download", "setup"):
            return
        if self.page == 1 or (self.compact and slug not in self.ready):
            self.navigate(0)
        if slug == self.agent:
            return
        resume = self.listening and slug in self.ready and not self.muted
        if self.listening or self.busy:
            self.stop()
        self.agent = slug
        self.error = ""
        if resume:
            self.toggle()
        else:
            self.refresh_controls()

    def toggle(self):
        if self.listening or self.busy == "start":
            self.stop()
        elif self.input.currentData() is not None and self.route and self.agent in self.ready:
            self.listening = True
            self.submit("start", self.input.currentData())

    def stop(self):
        self.engine.stop()
        self.busy = self.error = self.progress = ""
        self.listening = self.muted = False
        self.log.appendPlainText("Stopped. Discarded pending speech.")
        self.refresh_controls()

    def toggle_mute(self):
        if self.muted:
            self.muted = False
            self.submit("start", self.input.currentData())
        else:
            self.engine.stop()
            self.busy = self.error = self.progress = ""
            self.muted = True
            self.refresh_controls()

    def send_text(self):
        text = self.entry.text().strip()
        if not text or not self.send.isEnabled():
            return
        if len(text) > 280:
            self.error = "Shorten the line to 280 characters."
            self.guide()
            return
        self.entry.clear()
        self.submit("text", text)

    def guide(self):
        colors = visuals.colors
        if self.error:
            message, color = self.error, colors.error
        elif self.progress or self.busy:
            message, color = self.progress or MESSAGES[self.busy], colors.warn
        elif self.muted:
            message, color = "Microphone muted. Audio already playing can finish.", colors.warn
        elif self.listening:
            message, color = "Listening. Speak in Hindi or English, then pause to send.", colors.live
        elif self.agent not in self.ready:
            message, color = f"Download {BY_ID[self.agent][1]} to use this voice", colors.muted
        elif not self.route:
            message, color = "Open Settings to set up your virtual mic.", colors.warn
        elif not self.input.count():
            message, color = (
                "Connect a microphone and refresh devices in Settings. Typed speech is available.",
                colors.warn,
            )
        else:
            message, color = (
                f"Select {self.output_name} as the microphone in your call",
                colors.muted,
            )
        self.status.setText(message)
        self.status.setStyleSheet(f"color:{color}")

    def refresh_controls(self):
        ready = self.agent in self.ready
        name = BY_ID[self.agent][1]
        self.stage.select(self.agent)
        self.name.setText(name)
        self.current.setText(name)
        self.style_text.setText(BY_ID[self.agent][-1])
        self.quick.setCurrentIndex(self.quick.findData(self.agent))
        self.tune()
        locked = bool(self.busy or self.listening)
        can_send = ready and self.route and not self.busy
        self.input.setEnabled(not locked and bool(self.input.count()))
        self.quick.setEnabled(self.busy not in ("scan", "download", "setup"))
        self.reinstall.state(f"Download {name} again", "download", "quiet")
        self.reinstall.setVisible(ready)
        for control in (self.refresh, self.setup, self.reinstall, self.download):
            control.setEnabled(not locked)
        self.test.setVisible(ready)
        self.test.setEnabled(bool(can_send and not self.listening))
        self.download.setVisible(self.scanned and not ready)
        failed = self.error.startswith("Download failed")
        self.download.state("Retry download" if failed else "Download voice", "download", "primary")
        self.send.setEnabled(bool(can_send and not self.muted))
        self.mute.setEnabled(self.listening and self.busy != "start")
        if self.muted:
            self.mute.state("Unmute", "mic", "selected")
        else:
            self.mute.state("Mute", "mic-off", "normal")
        self.start.setEnabled(bool(self.listening or (can_send and self.input.count())))
        if self.listening:
            self.start.state("Stop listening", "square", "stop")
        else:
            self.start.state("Start listening", "mic", "primary")
        for slug, tile in self.roster.tiles.items():
            selected = slug == self.agent
            state = "Ready" if slug in self.ready else "Download"
            if not self.scanned:
                state = "Loading"
            if selected:
                if self.busy in ("download", "start", "test", "text"):
                    state = "Loading"
                elif self.listening and not self.muted:
                    state = "Active"
                caption = {
                    "Download": "Download required",
                    "Active": "Listening",
                    "Loading": "Loading…",
                    "Ready": "Ready",
                }[state]
                if self.busy == "download":
                    caption = "Downloading…"
                elif failed:
                    caption = "Download failed"
                elif self.muted:
                    caption = "Muted"
                elif self.busy in ("test", "text"):
                    caption = "Speaking" if self.engine.playback else "Preparing speech…"
                self.badge.setText(caption)
                ready_to_speak = state in ("Ready", "Active") and not self.muted
                color = visuals.colors.live if ready_to_speak else visuals.colors.warn
                self.signal.setStyleSheet(
                    f"background:{visuals.colors.error if failed else color}; border-radius:4px"
                )
            tile.status(selected, state)
            tile.setEnabled(self.busy not in ("scan", "download", "setup"))
        self.fit_labels()
        self.guide()

    def inventory(self, result):
        self.scanned = True
        self.ready, self.indexed = result
        self.roster.ready = self.ready
        self.roster.arrange()
        self.quick.clear()
        for slug in sorted(BY_ID, key=lambda s: s not in self.ready):
            self.quick.addItem(
                BY_ID[slug][1] + ("" if slug in self.ready else "   •   Download"), slug
            )

    def apply_devices(self, result):
        inputs, default, error, self.route, self.output_name = result
        previous = self.input.currentData()
        self.input.clear()
        self.input.setPlaceholderText("No input found")
        names = ["System default" if name == "default" else name for _, name in inputs]
        for (i, _), display in zip(inputs, names):
            # Keep the device ID in item data. Show it only to distinguish duplicates.
            if names.count(display) > 1:
                display = f"[{i}] {display}"
            self.input.addItem(display, i)
        if inputs:
            index = self.input.findData(previous) if previous is not None else -1
            self.input.setCurrentIndex(
                index if index >= 0 else max(0, self.input.findData(default))
            )
        if error:
            self.log.appendPlainText(error)
        self.log.appendPlainText(
            f"{len(inputs)} {'input' if len(inputs) == 1 else 'inputs'} found. {self.output_name} "
            + ("is ready." if self.route else "is unavailable.")
        )

    def check_updates(self):
        self.check.setEnabled(False)
        self.update_status.setText("Checking GitHub Releases…")
        events = self.engine.events

        def run():
            try:
                result = check_update()
            except (OSError, ValueError, KeyError, TypeError):
                result = "Couldn’t check for updates. Check your connection and try again."
            events.put(("updates", None, result))

        threading.Thread(target=run, daemon=True).start()

    def releases(self):
        QDesktopServices.openUrl(QUrl(f"https://github.com/{GITHUB_REPO}/releases"))

    def poll(self):
        for _ in range(32):
            try:
                kind, session, result = self.engine.events.get_nowait()
            except queue.Empty:
                return
            if kind == "updates":
                self.check.setEnabled(True)
                self.update_status.setText(result)
                continue
            if session != self.engine.session:
                continue
            if kind == "log":
                self.log.appendPlainText(result)
                continue
            if kind == "inventory":
                self.inventory(result)
                self.refresh_controls()
                continue
            if kind == "progress":
                self.progress = result
                self.refresh_controls()
                continue
            if kind != "sentence":
                self.busy = ""
            self.progress = ""
            if isinstance(result, Exception):
                self.log.appendPlainText(f"{kind.capitalize()} failed: {result}")
                if kind == "start":
                    self.listening = False
                if kind == "scan":
                    self.route = False
                if self.compact:
                    self.toggle_panel()
                self.error = (
                    f"{kind.capitalize()} failed. See the session log in Settings, then retry."
                )
                if "out of memory" in str(result).lower():
                    self.error = "Out of GPU memory. Close GPU-intensive apps and retry."
            elif kind in ("scan", "setup"):
                self.apply_devices(result)
            elif kind == "download":
                self.inventory(result)
            elif kind == "sentence":
                self.error = ""
            elif kind == "start":
                self.log.appendPlainText(f"Listening on {self.input.currentText()}.")
            self.refresh_controls()

    def animate(self):
        mic = self.engine.mic
        playback = self.engine.playback
        rms = 0
        if playback:
            start, levels = playback
            i = int((time.monotonic() - start) * 50)
            if 0 <= i < len(levels):
                rms = float(levels[i])
        self.input_meter.sample(mic.level if mic and not self.muted else 0)
        self.output_meter.sample(rms)
        active = mic or playback or self.input_meter.value or self.output_meter.value
        interval = 16 if active and not self.isMinimized() else 100
        if self.frames.interval() != interval:
            self.frames.setInterval(interval)

    def closeEvent(self, event):
        self.timer.stop()
        self.frames.stop()
        self.portraits.pool.clear()
        self.engine.close()
        super().closeEvent(event)


def main():
    application = QApplication(sys.argv)
    theme(application)
    window = App()
    window.show()
    application.exec()


if __name__ == "__main__":
    main()
