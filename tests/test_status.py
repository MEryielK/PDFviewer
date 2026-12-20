from pdfviewer import app as app_module
from pdfviewer.app import IDLE_SECONDS, duration, status_parts
from pdfviewer.chapters import chapter_at
from pdfviewer.dialogs import OptionsDialog
from pdfviewer.store import DocumentState

ENTRIES = [(1, "Part One", 0, 0.0), (2, "Chapter 1", 0, 0.0), (2, "Chapter 2", 4, 0.0), (1, "Part Two", 6, 0.0), (2, "Chapter 3", 7, 0.0)]
ALL = ["current_page", "pages", "pages_left", "chapter", "chapter_pages", "chapter_page", "to_next_chapter"]


def test_chapter_boundaries():
    assert chapter_at(ENTRIES, 0, 8) == ("Chapter 1", 0, 4)
    assert chapter_at(ENTRIES, 5, 8) == ("Chapter 2", 4, 6)  # a new part ends the chapter
    assert chapter_at(ENTRIES, 6, 8) == ("Part Two", 6, 7)
    assert chapter_at(ENTRIES, 7, 8) == ("Chapter 3", 7, 8)
    assert chapter_at([(1, "Late", 3, 0.0)], 1, 8) is None
    assert chapter_at([], 1, 8) is None


def test_status_texts():
    chapter = chapter_at(ENTRIES, 5, 8)
    assert status_parts(ALL, 5, 8, chapter) == [
        "Page 6 / 8", "2 pages left", "Chapter 2", "2 / 2 in chapter", "1 page to next chapter"
    ]
    assert status_parts(["pages", "to_next_chapter"], 7, 8, chapter_at(ENTRIES, 7, 8)) == ["8 pages", "1 page to the end"]
    assert status_parts(["current_page", "chapter"], 2, 8, None) == ["Page 3"]
    assert duration(59) == "0:59" and duration(3725) == "1:02:05"


def test_bottom_bar_follows_options(window, files):
    window.open_file(str(files / "outline.pdf"))
    window.view.go_to(4)
    assert window.status_label.text() == "Page 5 / 8     ·     Chapter 2     ·     2 pages to next chapter"
    dialog = OptionsDialog(window, app_module.STATUS_FIELDS, app_module.DISCORD_FIELDS)
    window.set_setting("status_fields", [])
    dialog.set_field("status_fields", "pages_left", True)
    assert window.status_label.text() == "3 pages left"
    window.set_setting("show_timer", False)
    assert window.timer_label.isHidden()


def test_timer_counts_pauses_and_persists(window, files, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(app_module, "clock", lambda: now[0])
    window.open_file(str(files / "mixed.pdf"))

    def wait(seconds):
        for _ in range(seconds):
            now[0] += 1
            window._tick()

    wait(10)
    assert window.timer_label.text() == "0:10"
    window.toggle_timer()  # the pause key
    wait(10)
    assert window.state["seconds"] == 10
    window.toggle_timer()
    window.last_input = now[0]
    wait(IDLE_SECONDS + 60)  # no input for 5 minutes stops the count
    assert window.state["seconds"] == 10 + IDLE_SECONDS
    window.last_input = now[0]  # any key or click resumes
    wait(5)
    assert window.state["seconds"] == 15 + IDLE_SECONDS
    window.close()
    assert DocumentState(str(files / "mixed.pdf"), 5)["seconds"] == 15 + IDLE_SECONDS
