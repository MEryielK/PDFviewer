"""Headless checks of the page view."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QWheelEvent

from conftest import app, press
from pdfviewer.app import KEY_STEP


def test_fit_width_after_scrolling_sideways(window, files):
    window.open_file(str(files / "mixed.pdf"))
    view = window.view
    for _ in range(3):
        press(view, Qt.Key.Key_Plus)
    for _ in range(40):
        press(view, Qt.Key.Key_L)
    press(view, Qt.Key.Key_Equal)

    page = dict(view._pages(0, view.viewport().height()))[view.current_page()]
    assert page.left() >= 0
    assert page.right() < view.viewport().width() * view.viewport().devicePixelRatioF()


def test_ctrl_wheel_zoom_keeps_point_under_mouse(window, files):
    window.open_file(str(files / "mixed.pdf"))
    view = window.view
    pos = QPointF(200, 300)
    zoom, before = view.zoom, view._point_at(pos)
    wheel = QWheelEvent(
        pos, view.viewport().mapToGlobal(pos), QPoint(), QPoint(0, 240),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    app.sendEvent(view.viewport(), wheel)

    after = view._point_at(pos)
    assert view.zoom == pytest.approx(zoom * 1.2 ** 2)
    assert after[0] == before[0]
    assert after[1:] == pytest.approx(before[1:], abs=1)


def test_g_does_not_swallow_the_next_key(window, files):
    window.open_file(str(files / "mixed.pdf"))
    press(window.view, Qt.Key.Key_G)
    press(window.view, Qt.Key.Key_J)
    assert window.view.verticalScrollBar().value() == KEY_STEP


def test_epub_pages_show_text(window, files):
    window.open_file(str(files / "book.epub"))
    assert len(window.view.document.page_sizes) > 1
    image = window.view.viewport().grab().toImage()
    assert any(
        QColor(image.pixel(x, y)).lightness() < 60
        for y in range(0, image.height(), 3)
        for x in range(0, image.width(), 3)
    )
