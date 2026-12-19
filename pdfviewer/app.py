"""The main window: the page view, driven by named actions."""

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QToolBar,
)

from .chapters import HeadingDetector
from .dialogs import ControlsDialog, OptionsDialog, native
from .document import Document, PasswordRequired
from .panels import ContentsPanel
from .store import DocumentState, Settings
from .view import DocumentView

APP_NAME = "PDFviewer"
KEY_STEP = 60  # logical px per j/k/h/l press
FILE_FILTER = "Documents (*.pdf *.epub);;All files (*)"

# Every command: id, label, default keys. The keyboard, the top bar and the
# Controls dialog all go through these; users override keys per id.
ACTIONS = [
    ("open", "Open file", ["Ctrl+O", "O"]),
    ("scroll_down", "Scroll down", ["J", "Down"]),
    ("scroll_up", "Scroll up", ["K", "Up"]),
    ("scroll_right", "Scroll right", ["L", "Right"]),
    ("scroll_left", "Scroll left", ["H", "Left"]),
    ("next_screen", "Next screen", ["Space", "PgDown"]),
    ("previous_screen", "Previous screen", ["Shift+Space", "PgUp"]),
    ("start", "Start of document", ["G", "Home"]),
    ("end", "End of document", ["Shift+G", "End"]),
    ("zoom_in", "Zoom in", ["+", "Ctrl++", "Ctrl+="]),
    ("zoom_out", "Zoom out", ["-", "Ctrl+-"]),
    ("fit_width", "Fit page to window width", ["=", "Ctrl+0"]),
    ("contents", "Contents", ["T"]),
    ("back", "Back to where you were", ["Alt+Left", "Backspace"]),
    ("fullscreen", "Full screen", ["F11"]),
    ("toggle_bars", "Show or hide the top and bottom bars", ["B"]),
    ("controls", "Controls (keys)", ["Ctrl+K"]),
    ("options", "Options", ["Ctrl+,"]),
    ("quit", "Quit", ["Ctrl+Q", "Ctrl+W"]),
]

# The top bar: action id and its short button text.
TOP_BAR = [("open", "Open"), ("contents", "Contents"), ("controls", "Controls"), ("options", "Options")]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.document = None
        self.state = None  # DocumentState of the open document
        self.entries = []  # chapters: (level, title, page, y)
        self.detector = None  # finds chapters when the document has no outline
        self.detect_timer = QTimer(self, interval=0, timeout=self._detect_step)
        self.settings = Settings()
        self.view = DocumentView(self)
        self.setCentralWidget(self.view)
        self.contents = ContentsPanel(self)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.contents)
        self.contents.hide()
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.actions = {}
        self._create_actions()
        self.top_bar = QToolBar("Top bar")
        self.top_bar.setMovable(False)
        self.top_bar.setFloatable(False)
        for name, text in TOP_BAR:
            self.actions[name].setIconText(text)
            self.top_bar.addAction(self.actions[name])
            # Keys belong to the pages: a focused button would swallow Space.
            self.top_bar.widgetForAction(self.actions[name]).setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.addToolBar(self.top_bar)
        self.view.setFocus()
        self.apply_settings()

    def _create_actions(self):
        view = self.view
        slots = {
            "open": self.open_dialog,
            "scroll_down": lambda: view.scroll_by(0, KEY_STEP),
            "scroll_up": lambda: view.scroll_by(0, -KEY_STEP),
            "scroll_right": lambda: view.scroll_by(KEY_STEP, 0),
            "scroll_left": lambda: view.scroll_by(-KEY_STEP, 0),
            "next_screen": lambda: view.scroll_screens(1),
            "previous_screen": lambda: view.scroll_screens(-1),
            "start": view.go_to_start,
            "end": view.go_to_end,
            "zoom_in": view.zoom_in,
            "zoom_out": view.zoom_out,
            "fit_width": view.fit_to_width,
            "contents": lambda: self.contents.setVisible(not self.contents.isVisible()),
            "back": view.back,
            "fullscreen": self.toggle_fullscreen,
            "toggle_bars": lambda: self.set_setting("show_bars", not self.settings["show_bars"]),
            "controls": lambda: ControlsDialog(self, ACTIONS).exec(),
            "options": lambda: OptionsDialog(self).exec(),
            "quit": self.close,
        }
        for name, label, _ in ACTIONS:
            action = QAction(label, self)
            action.triggered.connect(slots[name])
            self.addAction(action)
            self.actions[name] = action
        self.apply_keys()

    def apply_keys(self):
        """Give every action its keys: the user's own, or the defaults."""
        own = self.settings["keys"]
        for name, label, defaults in ACTIONS:
            keys = own.get(name, defaults)
            self.actions[name].setShortcuts([QKeySequence(key) for key in keys])
            self.actions[name].setToolTip(f"{label} ({native(keys)})" if keys else label)

    def set_setting(self, key, value):
        self.settings[key] = value
        self.settings_changed()

    def settings_changed(self):
        self.settings.save()
        self.apply_settings()

    def apply_settings(self):
        self.apply_keys()
        self.top_bar.setVisible(self.settings["show_bars"])

    def createPopupMenu(self):
        return None  # no right-click menu for hiding the bars: there is a key for that

    def open_dialog(self):
        folder = os.path.dirname(self.document.path) if self.document else ""
        path, _ = QFileDialog.getOpenFileName(self, "Open", folder, FILE_FILTER)
        if path:
            self.open_file(path)

    def open_file(self, path):
        try:
            document = self._load(path)
        except Exception as error:
            QMessageBox.warning(self, APP_NAME, f"Could not open {os.path.basename(path)}:\n{error}")
            return
        if document is None:  # password prompt cancelled
            return
        self._save_state()
        previous, self.document = self.document, document
        self.state = DocumentState(path)
        self.view.set_document(document)
        self.view.restore(self.state.get("position"), self.state.get("zoom"))
        if previous:
            previous.close()
        self.setWindowTitle(os.path.basename(path))
        self._load_chapters()

    def _load_chapters(self):
        self.detect_timer.stop()
        self.detector = None
        self.entries = self.document.toc()
        self.contents.set_status("")
        if not self.entries and "detected_chapters" in self.state:
            self.entries = [tuple(entry) for entry in self.state["detected_chapters"]]
            self._chapters_found()
        elif not self.entries:
            self.detector = HeadingDetector(self.document)
            self.detect_timer.start()
        self.contents.refresh()

    def _detect_step(self):
        if not self.detector.step():
            self.contents.set_status(f"Finding chapters… {self.detector.progress:.0%}")
            return
        self.detect_timer.stop()
        self.entries = self.detector.result()
        self.detector = None
        self.state["detected_chapters"] = self.entries
        self.state.save()
        self._chapters_found()
        self.contents.refresh()

    def _chapters_found(self):
        """Say that detected chapters are a guess, or that there are none."""
        self.contents.set_status(
            "This document has no table of contents; these chapters were found from heading sizes."
            if self.entries else "No chapters found."
        )

    def _save_state(self):
        if self.state is not None:
            self.state["position"] = self.view.position()
            self.state["zoom"] = None if self.view.fit_width else self.view.zoom
            self.state.save()

    def _load(self, path):
        password = None
        while True:
            try:
                return Document(path, password)
            except PasswordRequired:
                label = "Password:" if password is None else "Wrong password, try again:"
                password, ok = QInputDialog.getText(
                    self, APP_NAME, label, QLineEdit.EchoMode.Password
                )
                if not ok:
                    return None

    def toggle_fullscreen(self):
        self.setWindowState(self.windowState() ^ Qt.WindowState.WindowFullScreen)

    def dragEnterEvent(self, event):
        if self._dropped_file(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self._dropped_file(event)
        if path:
            self.open_file(path)

    @staticmethod
    def _dropped_file(event):
        urls = event.mimeData().urls()
        return urls[0].toLocalFile() if urls and urls[0].isLocalFile() else None

    def closeEvent(self, event):
        self.detect_timer.stop()
        self._save_state()
        self.view.set_document(None)
        if self.document:
            self.document.close()
            self.document = None
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    window = MainWindow()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(900, screen.width() * 9 // 10), screen.height() * 9 // 10)
    window.show()
    files = app.arguments()[1:]
    if files:
        window.open_file(files[0])
    if os.environ.get("PDFVIEWER_SMOKE_TEST"):
        QTimer.singleShot(0, lambda: _smoke_test(window))
    return app.exec()


def _smoke_test(window):
    """Quit with 0 if the opened file renders: lets CI check the packaged exe works."""
    try:
        ok = not window.document.render(0, 1, (0, 0, 72, 72))[2].isNull()
    except Exception:
        ok = False
    QApplication.exit(0 if ok else 1)
