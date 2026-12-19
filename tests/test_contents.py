"""Table of contents: outline, detected chapters, favourites, back."""

import pytest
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
    assert window.state["found_chapters"]["entries"]  # not searched again next time


def test_chapter_level_skips_a_lone_book_title():
    assert chapter_level([(1, "Book", 0, 0), (2, "One", 1, 0), (2, "Two", 5, 0)]) == 2
    assert chapter_level([(1, "One", 0, 0), (1, "Two", 5, 0), (2, "Sub", 6, 0)]) == 1
    assert chapter_level([]) == 1
    parts = [(1, "Part One", 0, 0), (2, "Chapter 1", 0, 0), (1, "Part Two", 5, 0), (2, "Chapter 2", 5, 0)]
    assert chapter_level(parts) == 2
    assert chapter_level([(1, "Part One", 0, 0), (1, "Part Two", 5, 0)]) == 1


def book_with_contents_page(path, dotted=False):
    """Like a calibre-made book: a bookmark for every page and none for the
    chapters, a printed contents page, and sections in the body's own type."""
    import pymupdf

    pdf = pymupdf.open()

    def page(*lines):
        new = pdf.new_page()
        for y, text, size in lines:
            new.insert_text((72, y), text, fontsize=size)
        return new

    def body(y, count):
        return [(y + 16 * i, "Body text that runs on and on to fill a whole line of the page.", 11) for i in range(count)]

    page((200, "A Book Title", 24))
    entries = [("Introduction", "1"), ("1. First Chapter", "3"), ("Old Habits", "4"),
               ("A Long Section Title That Wraps", "5"), ("2. Second Chapter", "7"), ("Index", "9")]
    contents = page((60, "Page vii", 9), (100, "Contents", 20))
    y = 140
    for title, number in entries:
        if dotted:
            contents.insert_text((72, y), f"{title} ........ {number}", fontsize=11)
        elif title.startswith("A Long"):
            contents.insert_text((72, y), "A Long Section Title", fontsize=11)
            contents.insert_text((72, y + 14), "That Wraps", fontsize=11)
            contents.insert_text((500, y), number, fontsize=11)
            y += 14
        else:
            contents.insert_text((72, y), title, fontsize=11)
            contents.insert_text((500, y), number, fontsize=11)
        y += 24
    page((100, "Introduction", 20), *body(140, 30))
    page(*body(80, 10), (260, "they kept their old habits.", 11), (276, "Old Habits.", 11), *body(292, 20))  # a decoy line
    page((100, "1.", 20), (126, "First Chapter", 20), *body(160, 20), (500, "Old Habits", 11), *body(520, 10))
    page(*body(80, 10), (260, "A Long Section Title That", 11), (276, "Wraps", 11), *body(292, 20))
    page((100, "2.", 20), (126, "Second Chapter", 20), *body(160, 30))
    page((100, "Index", 20), *body(140, 10))
    pdf.set_toc([[1, "cover", 1], [1, "page_vii", 2], *[[1, f"page_{i}", i + 2] for i in range(1, 7)]])
    pdf.save(path)


@pytest.mark.parametrize("dotted", [False, True], ids=["numbers on own lines", "dot leaders"])
def test_page_bookmarks_are_not_an_outline_and_the_contents_page_is_read(window, tmp_path, dotted):
    book_with_contents_page(tmp_path / "book.pdf", dotted)
    window.open_file(str(tmp_path / "book.pdf"))
    assert window.document.toc() == []  # only "cover" and "page_12" bookmarks
    wait_for_chapters(window)
    assert [(level, title, page) for level, title, page, _ in window.entries] == [
        (1, "Introduction", 2),
        (1, "1. First Chapter", 4),
        (2, "Old Habits", 4),  # not the "Old Habits." ending a paragraph on page 3
        (2, "A Long Section Title That Wraps", 5),
        (1, "2. Second Chapter", 6),
        (1, "Index", 7),
    ]
    assert "contents page" in window.contents.status.text()


def test_contents_page_lines():
    from pdfviewer.chapters import contents_titles

    assert contents_titles(["Introduction ........ 1", "1. First Chapter .... 3", "Habit 19", "A Long", "Title 20"]) == [
        ["Introduction"], ["1. First Chapter"], ["Habit"], ["A Long", "Title"],
    ]
    assert contents_titles(["Page viii", "Freedom", "90", "Love", "Letters", "xiv", "5"]) == [
        ["Page viii", "Freedom"], ["Love", "Letters"],  # roman page numbers too
    ]
