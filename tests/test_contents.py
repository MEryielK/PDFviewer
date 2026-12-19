"""Table of contents: outline, detected chapters, favourites, back."""

from conftest import app
from pdfviewer.chapters import chapter_level


def wait_for_chapters(window):
    while window.detector is not None:
        app.processEvents()


def titles(item):
    return [item.child(i).text(0) for i in range(item.childCount())]


def test_outline_is_an_indented_tree(window, files):
    window.open_file(str(files / "outline.pdf"))
    root = window.contents.tree.invisibleRootItem()
    assert titles(root) == ["Part One", "Part Two"]
    assert titles(root.child(0)) == ["Chapter 1", "Chapter 2"]
    assert titles(root.child(0).child(0)) == ["Section 1.1"]
    assert root.child(0).child(1).text(1) == "5"
    assert not window.contents.status.isVisible() or not window.contents.status.text()


def test_clicking_a_chapter_jumps_and_back_returns(window, files):
    window.open_file(str(files / "outline.pdf"))
    chapter_2 = window.contents.tree.invisibleRootItem().child(0).child(1)
    window.contents.clicked(chapter_2, 0)
    assert window.view.position()[0] == 4
    window.view.back()
    assert window.view.position()[0] == 0


def test_starred_chapters_are_listed_on_top_and_saved(window, files):
    window.open_file(str(files / "outline.pdf"))
    chapter_3 = window.contents.tree.invisibleRootItem().child(1).child(0)
    window.contents.clicked(chapter_3, 2)
    app.processEvents()
    top = window.contents.tree.invisibleRootItem().child(0)
    assert top.text(0) == "Favourites"
    assert titles(top) == ["Chapter 3"]
    assert top.child(0).text(2) == "★"
    assert window.state["favourites"] == ["2|7|Chapter 3"]


def test_chapters_are_found_from_heading_sizes(window, files):
    window.open_file(str(files / "headings.pdf"))
    wait_for_chapters(window)
    assert [(level, title, page) for level, title, page, _ in window.entries] == [
        (1, "Chapter 1 Opening", 0),
        (1, "Chapter 2 A Title On Two Lines", 3),
        (2, "A Section", 4),
    ]
    assert "heading sizes" in window.contents.status.text()
    assert window.state["detected_chapters"]  # not searched again next time


def test_chapter_level_skips_a_lone_book_title():
    assert chapter_level([(1, "Book", 0, 0), (2, "One", 1, 0), (2, "Two", 5, 0)]) == 2
    assert chapter_level([(1, "One", 0, 0), (1, "Two", 5, 0), (2, "Sub", 6, 0)]) == 1
    assert chapter_level([]) == 1
    parts = [(1, "Part One", 0, 0), (2, "Chapter 1", 0, 0), (1, "Part Two", 5, 0), (2, "Chapter 2", 5, 0)]
    assert chapter_level(parts) == 2
    assert chapter_level([(1, "Part One", 0, 0), (1, "Part Two", 5, 0)]) == 1
