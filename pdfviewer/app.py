"""The main window: just the page view, driven by the keyboard."""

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
)

from .document import Document, PasswordRequired
from .view import DocumentView

APP_NAME = "PDFviewer"
KEY_STEP = 60  # logical px per j/k/h/l press
FILE_FILTER = "Documents (*.pdf *.epub);;All files (*)"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.document = None
        self.view = DocumentView(self)
        self.setCentralWidget(self.view)
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self._bind_keys()

    def _bind_keys(self):
        view = self.view
        bindings = [
            (["Ctrl+O", "O"], self.open_dialog),
            (["J", "Down"], lambda: view.scroll_by(0, KEY_STEP)),
            (["K", "Up"], lambda: view.scroll_by(0, -KEY_STEP)),
            (["L", "Right"], lambda: view.scroll_by(KEY_STEP, 0)),
            (["H", "Left"], lambda: view.scroll_by(-KEY_STEP, 0)),
            (["Space", "PgDown"], lambda: view.scroll_screens(1)),
            (["Shift+Space", "PgUp"], lambda: view.scroll_screens(-1)),
            (["G", "Home"], view.go_to_start),
            (["Shift+G", "End"], view.go_to_end),
            (["+", "Ctrl++", "Ctrl+="], view.zoom_in),
            (["-", "Ctrl+-"], view.zoom_out),
            (["=", "Ctrl+0"], view.fit_to_width),
            (["F11"], self.toggle_fullscreen),
            (["Ctrl+Q", "Ctrl+W"], self.close),
        ]
        for keys, slot in bindings:
            action = QAction(self)
            action.setShortcuts([QKeySequence(key) for key in keys])
            action.triggered.connect(slot)
            self.addAction(action)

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
        previous, self.document = self.document, document
        self.view.set_document(document)
        if previous:
            previous.close()
        self.setWindowTitle(os.path.basename(path))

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
