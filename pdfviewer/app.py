"""The main window: the page view, driven by named actions."""

import os
import sys
import time

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QStyle,
    QToolBar,
    QToolButton,
)

from .chapters import HeadingDetector, chapter_at
from .dialogs import ControlsDialog, OptionsDialog, native
from .document import Document, PasswordRequired
from .panels import ContentsPanel, FootnotesPanel, NotesPanel, highlight_target
from .presence import COVER_HOURS, Presence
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
    ("notes", "Notes", ["N"]),
    ("footnotes", "Footnotes", ["F"]),
    ("highlight", "Highlight the selected text", ["Ctrl+H"]),
    ("copy", "Copy the selected text", ["Ctrl+C"]),
    ("back", "Back to where you were", ["Alt+Left", "Backspace"]),
    ("pause_timer", "Pause or resume the reading timer", ["P"]),
    ("dark_mode", "Dark mode", ["I"]),
    ("fullscreen", "Full screen", ["F11"]),
    ("toggle_bars", "Show or hide the top and bottom bars", ["B"]),
    ("controls", "Controls (keys)", ["Ctrl+K"]),
    ("options", "Options", ["Ctrl+,"]),
    ("quit", "Quit", ["Ctrl+Q", "Ctrl+W"]),
]

# Bottom bar fields: id and the name shown in Options.
STATUS_FIELDS = [
    ("current_page", "Current page"),
    ("pages", "Pages"),
    ("pages_left", "Pages left"),
    ("chapter", "Chapter"),
    ("chapter_pages", "Pages in chapter"),
    ("chapter_page", "Current page in chapter"),
    ("to_next_chapter", "Pages to next chapter"),
]
IDLE_SECONDS = 5 * 60  # the reading timer stops after this long without input
INPUT_EVENTS = {QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel}
clock = time.monotonic  # tests replace it to move time forward


def plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def status_parts(fields, page, pages, chapter):
    """Bottom bar texts for the enabled `fields`; page counts from 0 and
    `chapter` is chapter_at()'s answer."""
    on = set(fields)
    parts = []
    if {"current_page", "pages"} <= on:
        parts.append(f"Page {page + 1} / {pages}")
    elif "current_page" in on:
        parts.append(f"Page {page + 1}")
    elif "pages" in on:
        parts.append(plural(pages, "page"))
    if "pages_left" in on:
        parts.append(plural(pages - page - 1, "page") + " left")
    if chapter:
        title, start, end = chapter
        if "chapter" in on:
            parts.append(title)
        if {"chapter_page", "chapter_pages"} <= on:
            parts.append(f"{page - start + 1} / {end - start} in chapter")
        elif "chapter_page" in on:
            parts.append(f"Page {page - start + 1} of chapter")
        elif "chapter_pages" in on:
            parts.append(plural(end - start, "page") + " in chapter")
        if "to_next_chapter" in on:
            parts.append(plural(end - page, "page") + (" to next chapter" if end < pages else " to the end"))
    return parts


# What Discord can show: id and the name shown in Options.
DISCORD_FIELDS = [("title", "Document title")] + STATUS_FIELDS + [("time", "Time spent reading")]


def fit(text):
    return text[:128].ljust(2, "\u2800")  # Discord takes 2 to 128 characters; U+2800 is a blank


def discord_activity(fields, title, page, pages, chapter, start):
    """The activity Discord shows: the title on the first line, the page and
    chapter fields on the second, and the time read since `start` (Unix time)."""
    activity = {}
    if "title" in fields:
        activity["details"] = fit(title)
    parts = status_parts(fields, page, pages, chapter)
    if parts:
        activity["state"] = fit(" · ".join(parts))
    if "time" in fields and start is not None:
        activity["timestamps"] = {"start": start}
    return activity


def duration(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


# The top bar: action id and its short button text.
TOP_BAR = [
    ("open", "Open"),
    ("contents", "Contents"),
    ("notes", "Notes"),
    ("footnotes", "Footnotes"),
    ("dark_mode", "Dark mode"),
    ("controls", "Controls"),
    ("options", "Options"),
]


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
        self.notes = NotesPanel(self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.notes)
        self.notes.hide()
        self.footnotes = FootnotesPanel(self)
        self.footnotes.hide()
        self.footnotes.place()
        self.view.highlight_clicked.connect(self.notes.show_highlight)
        self._create_bottom_bar()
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
            "pause_timer": self.toggle_timer,
            "notes": lambda: self.notes.setVisible(not self.notes.isVisible()),
            "footnotes": lambda: self.footnotes.setVisible(not self.footnotes.isVisible()),
            "highlight": self.highlight,
            "copy": lambda: view.selection and QApplication.clipboard().setText(view.selected_text()),
            "back": view.back,
            "fullscreen": self.toggle_fullscreen,
            "toggle_bars": lambda: self.set_setting("show_bars", not self.settings["show_bars"]),
            "dark_mode": lambda: self.set_setting("dark_mode", not self.settings["dark_mode"]),
            "controls": lambda: ControlsDialog(self, ACTIONS).exec(),
            "options": lambda: OptionsDialog(self, STATUS_FIELDS, DISCORD_FIELDS).exec(),
            "quit": self.close,
        }
        for name, label, _ in ACTIONS:
            action = QAction(label, self)
            action.triggered.connect(slots[name])
            self.addAction(action)
            self.actions[name] = action
        self.actions["dark_mode"].setCheckable(True)  # its top bar button stays down while on
        self.apply_keys()

    def apply_keys(self):
        """Give every action its keys: the user's own, or the defaults."""
        own = self.settings["keys"]
        for name, label, defaults in ACTIONS:
            keys = own.get(name, defaults)
            self.actions[name].setShortcuts([QKeySequence(key) for key in keys])
            self.actions[name].setToolTip(f"{label} ({native(keys)})" if keys else label)

    def key_text(self, name):
        """An action's first key, as the user would write it."""
        return self.actions[name].shortcut().toString(QKeySequence.SequenceFormat.NativeText)

    def set_setting(self, key, value):
        self.settings[key] = value
        self.settings_changed(key)

    def settings_changed(self, key, *more):
        """Save the settings named and apply all of them."""
        self.settings.save(key, *more)
        self.apply_settings()

    def apply_settings(self):
        self.apply_keys()
        self.top_bar.setVisible(self.settings["show_bars"])
        self.statusBar().setVisible(self.settings["show_bars"])
        self.timer_label.setVisible(self.settings["show_timer"])
        self.timer_button.setVisible(self.settings["show_timer"])
        self.update_status()
        settings = self.settings
        self.actions["dark_mode"].setChecked(settings["dark_mode"])
        self.view.set_dark(("smart" if settings["smart_dark"] else "flat") if settings["dark_mode"] else None)
        self.view.set_background(
            settings["background"],
            settings["background_image"],
            settings["background_blur"],
            settings["background_opacity"] / 100,
        )
        self.view.set_highlight_color(settings["highlight_color"])
        self.view.notes_on_hover = settings["notes_on_hover"]
        self.view.footnote_preview = settings["footnote_preview"]
        if self.notes.color != settings["highlight_color"]:
            self.notes.color = settings["highlight_color"]
            self.notes.refresh()
        self.contents.refresh()

    def highlight(self):
        if not self.view.selection:
            self.statusBar().showMessage("Select text first: drag over it.", 4000)
            return
        highlights = self.state.setdefault("highlights", [])
        highlights.append({
            "rects": self.view.selection_boxes(),
            "text": self.view.selected_text(),
            "title": "",
            "notes": "",
            "in_contents": False,
        })
        highlights.sort(key=highlight_target)
        self.state.save("highlights")
        self.view.clear_selection()
        self.highlights_changed()
        if not self.notes.isVisible():
            self.statusBar().showMessage(f"Highlighted. {self.key_text('notes')} shows your notes.", 4000)

    def highlights_changed(self):
        self.notes.refresh()
        self.contents.refresh()
        self.view.viewport().update()

    def _create_bottom_bar(self):
        bar = self.statusBar()
        bar.setSizeGripEnabled(False)
        self.status_label = QLabel()
        self.status_label.setContentsMargins(6, 0, 0, 0)
        self.timer_label = QLabel()
        self.timer_button = QToolButton()
        self.timer_button.setAutoRaise(True)
        self.timer_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.timer_button.clicked.connect(self.toggle_timer)
        bar.addWidget(self.status_label, 1)
        bar.addPermanentWidget(self.timer_label)
        bar.addPermanentWidget(self.timer_button)
        self.presence = None  # Discord Rich Presence, made when first turned on
        self.presence_start = None  # Unix time Discord counts the reading time from
        self.cover = None  # PNG of the open document's cover, made when first needed
        self.timer_running = True  # the user's pause button; idle and minimized pause too
        self.last_input = self.last_tick = clock()
        self.ticker = QTimer(self, interval=1000, timeout=self._tick)
        self.ticker.start()
        QApplication.instance().installEventFilter(self)
        self.view.verticalScrollBar().valueChanged.connect(self.update_status)
        self.view.verticalScrollBar().rangeChanged.connect(self.update_status)

    def update_status(self):
        if not self.document:
            self.status_label.clear()
            return
        page, pages = self.view.current_page(), len(self.document.page_sizes)
        chapter = chapter_at(self.entries, page, pages)
        self.status_label.setText("     ·     ".join(status_parts(self.settings["status_fields"], page, pages, chapter)))
        self._show_timer()

    def reading(self):
        """Whether the reading timer counts right now."""
        return (
            self.document is not None
            and self.timer_running
            and not self.isMinimized()
            and clock() - self.last_input <= IDLE_SECONDS
        )

    def _tick(self):
        now = clock()
        if self.reading():
            before = self.state.get("seconds", 0)
            self.state["seconds"] = before + now - self.last_tick
            if int(before) // 60 != int(self.state["seconds"]) // 60:  # each minute, so a crash loses little
                self.state.save("seconds")
        self.last_tick = now
        self._show_timer()

    def _show_timer(self):
        seconds = self.state.get("seconds", 0) if self.state else 0
        self.timer_label.setText(duration(seconds))
        self.timer_label.setEnabled(self.reading())  # greyed while not counting
        icon = QStyle.StandardPixmap.SP_MediaPause if self.timer_running else QStyle.StandardPixmap.SP_MediaPlay
        self.timer_button.setIcon(self.style().standardIcon(icon))
        self.timer_button.setToolTip(("Pause" if self.timer_running else "Resume") + " the reading timer")
        self.update_presence()

    def update_presence(self):
        """Keep Discord showing the open document, or nothing when turned off."""
        if not (self.settings["discord"] and self.document):
            if self.presence:
                self.presence.show(None)
            return
        if self.presence is None:
            self.presence = Presence()
            self.presence.uploaded.connect(self._cover_uploaded)
        if not self.reading():
            self.presence_start = None
        elif self.presence_start is None:
            self.presence_start = int(time.time() - self.state.get("seconds", 0))
        page, pages = self.view.current_page(), len(self.document.page_sizes)
        activity = discord_activity(
            self.settings["discord_fields"], self.document.title, page, pages,
            chapter_at(self.entries, page, pages), self.presence_start,
        )
        cover = None
        if self.settings["discord_cover"]:
            # shortcut: a document left open past the upload's 72 hours keeps the
            # dead address until it is reopened; re-upload in the worker if that matters.
            url, uploaded = self.state.get("cover", [None, 0])
            if url and time.time() - uploaded < (COVER_HOURS - 2) * 3600:
                cover = (self.state, url)
            else:
                if self.cover is None:
                    self.cover = self.document.cover_png()
                cover = (self.state, self.cover)
        self.presence.show(activity, cover)

    def _cover_uploaded(self, owner, url):
        if owner is self.state:  # an older state of a reopened file must not overwrite the file's newer one
            self.state["cover"] = [url, time.time()]
            self.state.save("cover")

    def toggle_timer(self):
        self.timer_running = not self.timer_running
        self._show_timer()

    def eventFilter(self, watched, event):
        if event.type() in INPUT_EVENTS:
            self.last_input = clock()
        return False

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
        self.state = DocumentState(path, len(document.page_sizes))
        self.view.set_document(document)
        self.view.restore(self.state.get("position"), self.state.get("zoom"))
        self.view.highlights = self.state.setdefault("highlights", [])
        self.notes.refresh()
        self.footnotes.reset()
        if previous:
            previous.close()
        self.setWindowTitle(os.path.basename(path))
        self._load_chapters()
        self.timer_running = True
        self.last_input = self.last_tick = clock()
        self.presence_start = self.cover = None
        self.update_status()

    def _load_chapters(self):
        self.detect_timer.stop()
        self.detector = None
        self.entries = self.document.toc()
        self.contents.set_status("")
        found = self.state.get("found_chapters")  # was "detected_chapters" before contents pages were read
        if not self.entries and found:
            self.entries = [tuple(entry) for entry in found["entries"]]
            self._chapters_found(found["from"])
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
        self.state["found_chapters"] = {"from": self.detector.source, "entries": self.entries}
        self.state.pop("detected_chapters", None)
        self.state.save("found_chapters", "detected_chapters")
        self._chapters_found(self.detector.source)
        self.detector = None
        self.contents.refresh()
        self.update_status()

    def _chapters_found(self, source):
        """Say that found chapters are a guess, and from what; or that there are none."""
        self.contents.set_status(
            f"This document has no usable outline; these chapters were found from its {source}."
            if self.entries else "No chapters found."
        )

    def _save_state(self):
        if self.state is not None:
            self.state["position"] = self.view.position()
            self.state["zoom"] = None if self.view.fit_width else self.view.zoom
            self.state.save("position", "zoom", "seconds")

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
        self.footnotes.search_timer.stop()
        self.ticker.stop()
        QApplication.instance().removeEventFilter(self)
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
