"""Shared fixtures: a headless app, sample documents and a fresh window."""

import os
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pdfviewer.app import MainWindow

app = QApplication.instance() or QApplication([])


@pytest.fixture(scope="session")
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
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("PDFVIEWER_HOME", str(tmp_path / "home"))  # fresh settings per test
    window = MainWindow()
    window.resize(800, 900)
    window.show()
    QTest.qWaitForWindowExposed(window)
    yield window
    window.close()


def press(view, key, modifiers=None):
    QTest.keyClick(view.viewport(), key, *([modifiers] if modifiers else []))
    app.processEvents()
