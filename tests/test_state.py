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


def test_notes_survive_another_app_saving_the_file(window, tmp_path, files):
    import pymupdf

    path = str(tmp_path / "book.pdf")
    pdf = pymupdf.open()
    for _ in range(3):
        pdf.new_page().insert_text((72, 100), "words", fontsize=14)
    pdf.save(path)
    window.open_file(path)
    window.state["highlights"] = [{"rects": [[1, 72, 86, 120, 102]], "text": "words", "title": "Mine", "notes": "", "in_contents": False}]
    window.state.save("highlights")

    pdf = pymupdf.open(path)  # another app adds to the file: its bytes, so its key, change
    pdf.set_metadata({"title": "Changed elsewhere"})
    pdf.saveIncr()
    pdf.close()
    window.open_file(path)
    assert window.state["highlights"][0]["title"] == "Mine"

    window.open_file(str(files / "mixed.pdf"))  # let go of the file: Windows cannot replace an open one
    pdf = pymupdf.open()  # a different book in its place: its own, empty state
    pdf.new_page()
    pdf.save(path)
    window.open_file(path)
    assert "highlights" not in window.state or not window.state["highlights"]


def test_two_windows_keep_each_others_changes(window, files):
    from pdfviewer.store import DocumentState, Settings

    first, second = Settings(), Settings()
    first["dark_mode"] = True
    first.save("dark_mode")
    second["show_bars"] = False
    second.save("show_bars")
    assert Settings()["dark_mode"] is True and Settings()["show_bars"] is False

    path = str(files / "mixed.pdf")
    reading, writing = DocumentState(path, 5), DocumentState(path, 5)
    writing["highlights"] = ["a highlight"]
    writing.save("highlights")
    reading["seconds"] = 60  # the idle window's minute save
    reading.save("seconds")
    assert DocumentState(path, 5)["highlights"] == ["a highlight"]


def test_password_protected_pdf(window, tmp_path, monkeypatch):
    import pymupdf

    path = str(tmp_path / "locked.pdf")
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "secret")
    pdf.save(path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="owner")
    asked = []

    def answer(replies):
        def get_text(parent, title, label, mode):
            asked.append(label)
            return replies.pop(0)
        monkeypatch.setattr("pdfviewer.app.QInputDialog.getText", get_text)

    answer([("", False)])  # cancelled: nothing opens
    window.open_file(path)
    assert window.document is None and asked == ["Password:"]

    asked.clear()
    answer([("bad", True), ("pw", True)])
    window.open_file(path)
    assert asked == ["Password:", "Wrong password, try again:"]
    assert window.document.words(0)[0][4] == "secret"
