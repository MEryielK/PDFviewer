"""Headless checks of the real window. Run with `python -m pytest`."""

import os
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pdfviewer.app import KEY_STEP, MainWindow

app = QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    folder = tmp_path_factory.mktemp("docs")
    pdf = pymupdf.open()
    for i in range(5):
        # One landscape page makes the strip wider than the portrait pages.
        width, height = (792, 612) if i == 2 else (612, 792)
        pdf.new_page(width=width, height=height).insert_text((72, 100), f"Page {i + 1}", fontsize=36)
    pdf.save(folder / "mixed.pdf")

    with zipfile.ZipFile(folder / "book.epub", "w") as epub:
        epub.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        epub.writestr(
            "META-INF/container.xml",
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        epub.writestr(
            "content.opf",
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="c1"/></spine></package>',
        )
        epub.writestr(
            "ch1.xhtml",
            '<html xmlns="http://www.w3.org/1999/xhtml"><body><h1>Chapter</h1>'
            + "<p>Some words to fill the page.</p>" * 200
            + "</body></html>",
        )
    return folder


@pytest.fixture
def window():
    window = MainWindow()
    window.resize(800, 900)
    window.show()
    QTest.qWaitForWindowExposed(window)
    yield window
    window.close()


def press(view, key):
    QTest.keyClick(view.viewport(), key)
    app.processEvents()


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
