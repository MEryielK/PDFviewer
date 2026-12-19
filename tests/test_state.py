"""Settings and per-document state survive closing the app."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest

from conftest import press
from pdfviewer.app import MainWindow


def reopen(window):
    window.close()
    again = MainWindow()
    again.resize(800, 900)
    again.show()
    QTest.qWaitForWindowExposed(again)
    return again


def test_reopening_returns_to_page_and_zoom(window, files):
    window.open_file(str(files / "mixed.pdf"))
    press(window.view, Qt.Key.Key_Plus)
    window.view.go_to(3, 100)
    zoom, position = window.view.zoom, window.view.position()

    again = reopen(window)
    again.open_file(str(files / "mixed.pdf"))
    assert again.view.zoom == zoom
    assert again.view.position() == position
    again.close()


def test_fit_width_is_remembered_as_fit_width(window, files):
    window.open_file(str(files / "mixed.pdf"))
    again = reopen(window)
    again.open_file(str(files / "mixed.pdf"))
    assert again.view.fit_width
    again.close()


def test_own_keys_replace_the_defaults(window):
    window.settings["keys"]["zoom_in"] = ["Z"]
    window.apply_keys()
    assert window.actions["zoom_in"].shortcuts() == [QKeySequence("Z")]
    assert window.actions["zoom_out"].shortcuts()[0] == QKeySequence("-")
