import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QMessageBox, QPushButton

from pdfviewer.document import Document
from pdfviewer.store import DocumentState
from tests.conftest import app, press


@pytest.fixture
def text_pdf(tmp_path):
    pdf = pymupdf.open()
    first = pdf.new_page()
    first.insert_text((72, 100), "alpha beta gamma", fontsize=14)
    first.insert_text((72, 130), "delta epsilon", fontsize=14)
    pdf.new_page().insert_text((72, 100), "zeta eta", fontsize=14)
    turned = pdf.new_page(width=300, height=400)
    turned.insert_text((20, 50), "sideways", fontsize=12)
    turned.set_rotation(90)
    pdf.set_toc([[1, "One", 1], [1, "Two", 2]])
    path = str(tmp_path / "text.pdf")
    pdf.save(path)
    return path


def spot(view, word):
    """Viewport position of the middle of a word."""
    for page in range(len(view.document.page_sizes)):
        for x0, y0, x1, y1, text, *_ in view.document.words(page):
            if text == word:
                x = view._origin_x() + view._page_x(page) + (x0 + x1) / 2 * view.zoom
                y = view._tops[page] + (y0 + y1) / 2 * view.zoom - view.verticalScrollBar().value()
                return QPoint(round(x), round(y))
    raise LookupError(word)


def drag(view, start, end):
    port = view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(view, start))
    QTest.mouseMove(port, spot(view, end))
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(view, end))


def test_select_copy_and_highlight(window, text_pdf):
    window.open_file(text_pdf)
    view = window.view
    drag(view, "delta", "beta")  # backwards works too
    assert view.selected_text() == "beta gamma\ndelta"
    press(view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == "beta gamma\ndelta"
    press(view, Qt.Key.Key_H, Qt.KeyboardModifier.ControlModifier)
    assert view.selection is None
    [highlight] = window.state["highlights"]
    assert highlight["text"] == "beta gamma\ndelta"
    assert [box[0] for box in highlight["rects"]] == [0, 0]  # one box per line
    assert view._highlight_at(spot(view, "gamma")) is highlight
    assert view._highlight_at(spot(view, "alpha")) is None
    # A click (no drag) on a highlight opens its notes, ready for a title.
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(view, "gamma"))
    assert window.notes.isVisible()
    title = window.notes.entries[id(highlight)][1]
    QTest.keyClicks(title, "Greek")
    window.notes.save_timer.timeout.emit()
    assert DocumentState(text_pdf, 3)["highlights"][0]["title"] == "Greek"


def test_highlights_in_contents_and_reopen(window, text_pdf, files, monkeypatch):
    window.open_file(text_pdf)
    drag(window.view, "zeta", "eta")
    window.highlight()
    frame, title = window.notes.entries[id(window.state["highlights"][0])]
    title.setText("Last words")
    title.textEdited.emit("Last words")
    frame.findChild(QCheckBox).setChecked(True)  # In contents
    two = window.contents.tree.topLevelItem(1)
    assert two.text(0) == "Two" and two.child(0).text(0) == "Last words" and two.child(0).text(1) == "2"
    window.contents.show_highlights.setChecked(False)
    assert window.contents.tree.topLevelItem(1).childCount() == 0
    assert not window.settings["highlights_in_contents"]

    window.open_file(str(files / "mixed.pdf"))
    assert window.view.highlights == [] and window.notes.entries == {}
    window.open_file(text_pdf)
    assert [h["title"] for h in window.view.highlights] == ["Last words"]
    # Deleting one with a title or notes asks first.
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: asked.append(args) or QMessageBox.StandardButton.Yes)
    frame = window.notes.entries[id(window.view.highlights[0])][0]
    [delete] = [b for b in frame.findChildren(QPushButton) if b.text() == "Delete"]
    delete.click()
    assert len(asked) == 1
    assert window.state["highlights"] == [] and window.view.highlights == []


def test_words_on_a_turned_page(text_pdf):
    document = Document(text_pdf)
    [(x0, y0, x1, y1, text, *_)] = document.words(2)
    width, height = document.page_sizes[2]
    assert text == "sideways" and (width, height) == (400, 300)
    assert 330 < x0 < x1 < 400 and 0 < y0 < y1 < 100  # reads top to bottom near the right edge


def test_click_without_highlight_selects_nothing(window, text_pdf):
    window.open_file(text_pdf)
    QTest.mouseClick(window.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot(window.view, "alpha"))
    app.processEvents()
    assert window.view.selection is None and not window.notes.isVisible()
    window.highlight()  # nothing selected: only a hint
    assert window.state.get("highlights") == []
