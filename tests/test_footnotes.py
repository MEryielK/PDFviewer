import zipfile

import pymupdf
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from pdfviewer.document import Document

BODY = '<p style="font-size:11pt">{}</p>'
NOTE = '<p style="font-size:8pt">{}</p>'


@pytest.fixture
def notes_pdf(tmp_path):
    pdf = pymupdf.open()
    first = pdf.new_page()
    first.insert_htmlbox(pymupdf.Rect(72, 72, 520, 300), "".join([
        BODY.format("The fox ran away<sup>1</sup> from the dog. It was fast.<sup>2</sup> Then it slept."),
        BODY.format("Another paragraph ends here.<sup>3</sup>"),
        BODY.format("The last one ends on the hill<sup>4</sup>"),
    ]))
    first.insert_htmlbox(pymupdf.Rect(72, 700, 520, 800), "".join([
        NOTE.format("<sup>1</sup> Away means far."),
        NOTE.format("2. Fast as wind."),
        NOTE.format("<sup>3</sup> The end."),
    ]))
    second = pdf.new_page()
    second.insert_htmlbox(pymupdf.Rect(72, 72, 520, 200), BODY.format("Linked, see this<sup>5</sup> and more words after it."))
    second.insert_htmlbox(pymupdf.Rect(72, 700, 520, 800), NOTE.format("<sup>4</sup> The hill is green."))
    third = pdf.new_page()
    third.insert_htmlbox(pymupdf.Rect(72, 300, 520, 400), BODY.format("Five: a note the link points to."))
    path = str(tmp_path / "notes.pdf")
    pdf.save(path)
    pdf = pymupdf.open(path)
    [five] = [ref for ref in Document(path).footnotes(1)["refs"] if ref["mark"] == "5"]
    pdf[1].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(five["box"]), "page": 2, "to": pymupdf.Point(72, 300)})
    pdf.saveIncr()
    return path


def words_in(document, page, boxes):
    return [w[4] for w in document.words(page) if any(
        b[0] - 1 <= (w[0] + w[2]) / 2 <= b[2] + 1 and b[1] - 1 <= (w[1] + w[3]) / 2 <= b[3] + 1 for b in boxes
    )]


def test_what_each_marker_is_about(notes_pdf):
    document = Document(notes_pdf)
    refs = {ref["mark"]: ref for ref in document.footnotes(0)["refs"]}
    assert words_in(document, 0, refs["1"]["region"]) == ["away1"]  # mid-paragraph, no full stop: a word
    assert words_in(document, 0, refs["2"]["region"]) == ["It", "was", "fast.2"]  # after a full stop: the sentence
    assert words_in(document, 0, refs["3"]["region"]) == ["Another", "paragraph", "ends", "here.3"]  # the paragraph
    assert words_in(document, 0, refs["4"]["region"])[0] == "The"  # unsure: the paragraph
    notes = {note["mark"]: note["text"] for note in document.footnotes(0)["notes"]}
    assert notes == {"1": "Away means far.", "2": "Fast as wind.", "3": "The end."}


def test_finding_notes_and_marks(notes_pdf):
    document = Document(notes_pdf)
    refs = {ref["mark"]: ref for ref in document.footnotes(0)["refs"]}
    assert document.note_for(0, refs["1"])[::2] == (0, "Away means far.")
    assert document.note_for(0, refs["4"])[::2] == (1, "The hill is green.")  # on a later page
    assert document.note_for(0, refs["4"], pages=0) is None
    [five] = document.footnotes(1)["refs"]
    assert five["target"] == (2, 300) and document.note_for(1, five)[::2] == (2, "Five: a note the link points to.")
    [hill] = document.footnotes(1)["notes"]
    page, boxes = document.ref_for(1, hill)  # back from a note to its mark
    assert page == 0 and refs["4"]["box"] in boxes


def at(view, page, box):
    """Viewport position of the middle of a box on a page."""
    x = view._origin_x() + view._page_x(page) + (box[0] + box[2]) / 2 * view.zoom
    y = view._tops[page] + (box[1] + box[3]) / 2 * view.zoom - view.verticalScrollBar().value()
    return QPoint(round(x), round(y))


def test_hover_lights_and_click_jumps(window, notes_pdf):
    window.open_file(notes_pdf)
    view = window.view
    start = view.position()
    one = next(ref for ref in view.document.footnotes(0)["refs"] if ref["mark"] == "1")
    word = at(view, 0, one["region"][0])
    QTest.mouseMove(view.viewport(), word)
    assert view._lit == (0, one["region"] + [one["box"]])
    assert view.viewport().cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert view._tip(view._target_at(word)) == ""
    window.set_setting("footnote_preview", True)
    assert view._tip(view._target_at(word)) == "Away means far."

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, word)
    [note] = [n for n in view.document.footnotes(0)["notes"] if n["mark"] == "1"]
    assert view._flash == (0, note["area"])
    assert view.position()[0] == 0 and abs(view.position()[1] - (note["y"] - 24)) < 2
    # The note's own marker leads back to the text.
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, at(view, 0, note["box"]))
    assert view._flash == (0, one["region"] + [one["box"]])
    view.back()
    view.back()
    assert view.position() == start


def test_epub_notes_follow_their_links(tmp_path):
    """EPUB notes are plain links: <sup><a href="#n1">1</a></sup> to a paragraph
    starting with its number, which links back."""
    body = "".join(f'<p>Paragraph {i} is about things<sup><a id="r{i}" href="#n{i}">{i}</a></sup> here.</p>' for i in (1, 2, 3))
    body += "<p>" + "Filler text goes on. " * 300 + "</p>"
    body += "".join(f'<p id="n{i}"><a href="#r{i}">{i}</a> Note {i} explains it.</p>' for i in (1, 2, 3))
    path = tmp_path / "notes.epub"
    with zipfile.ZipFile(path, "w") as epub:
        epub.writestr("mimetype", "application/epub+zip")
        epub.writestr("META-INF/container.xml", (
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
        ))
        epub.writestr("book.opf", (
            '<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>N</dc:title><dc:identifier id="id">n</dc:identifier></metadata>'
            '<manifest><item id="c" href="c.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c"/></spine></package>'
        ))
        epub.writestr("c.xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>c</title></head><body>{body}</body></html>')
    document = Document(str(path))
    refs = {ref["mark"]: ref for ref in document.footnotes(0)["refs"]}
    last = len(document.page_sizes) - 1
    for mark in "123":
        page, _, text = document.note_for(0, refs[mark])
        assert text == f"Note {mark} explains it."
    assert any(link["target"][0] == 0 for link in document.footnotes(last)["links"])  # the way back


def test_italic_numbers_are_markers(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page().insert_htmlbox(pymupdf.Rect(72, 72, 520, 400), "".join([
        BODY.format("The fox ran away<i>12</i> from the dog. It was fast.<i>3</i> Then it slept."),
        BODY.format("Not <i>123</i>, nor <i>Catch 22</i>, nor <i>7 words</i> in italics."),
        BODY.format("<i>9</i> starts this paragraph, so it is a page number, not a note."),
    ]))
    pdf.save(tmp_path / "italic.pdf")
    document = Document(str(tmp_path / "italic.pdf"))
    refs = {ref["mark"]: ref for ref in document.footnotes(0)["refs"]}
    assert set(refs) == {"12", "3"}
    assert words_in(document, 0, refs["12"]["region"]) == ["away12"]
    assert words_in(document, 0, refs["3"]["region"]) == ["It", "was", "fast.3"]
    assert document.footnotes(0)["notes"] == []


def test_smaller_numbers_stuck_to_a_word(tmp_path):
    """Like books converted by calibre: "pleasure.11" with a slightly smaller
    11 on the line itself, and its note "11Ibid., p. 66." in small print."""
    small = '<span style="font-size:9pt">{}</span>'
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 400), "".join([
        BODY.format("Repetition is a source of pleasure." + small.format("11")),
        BODY.format("It costs " + small.format("12") + " dollars, and H" + small.format("2") + "O is water"
                    + small.format("123") + ", in the year 1990."),
    ]))
    page.insert_htmlbox(pymupdf.Rect(72, 700, 520, 800), "".join([
        NOTE.format("11<i>Ibid.</i>, p. 66."),
        NOTE.format("3rd edition, 1990."),
    ]))
    pdf.save(tmp_path / "stuck.pdf")
    document = Document(str(tmp_path / "stuck.pdf"))
    found = document.footnotes(0)
    refs = {ref["mark"]: ref for ref in found["refs"]}
    # "12" has a space before it, "123" is too long and the "2" of H2O follows a single letter.
    assert set(refs) == {"11"}
    assert words_in(document, 0, refs["11"]["region"])[-1] == "pleasure.11"
    assert [(note["mark"], note["text"]) for note in found["notes"]] == [("11", "Ibid., p. 66.")]
    page, _, text = document.note_for(0, refs["11"])
    assert text == "Ibid., p. 66."
    assert found["notes"][0]["box"][2] - found["notes"][0]["box"][0] < 12  # only the "11" of "11Ibid.,"


def test_several_notes_in_one_block(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 200), BODY.format("One<sup>3</sup> two<sup>4</sup> three<sup>5</sup> words here. " + "More body text. " * 20))
    # One paragraph of small print, a line break before each note.
    page.insert_htmlbox(pymupdf.Rect(72, 700, 300, 800), NOTE.format(
        "3 Faulkner, Light in August, 1932, the Modern Library edition with a long title<br>"
        "4 Kubie, Neurotic Distortion, 1961.<br>5 Kubie, p. 141."
    ))
    pdf.save(tmp_path / "block.pdf")
    document = Document(str(tmp_path / "block.pdf"))
    notes = {note["mark"]: note["text"] for note in document.footnotes(0)["notes"]}
    assert notes["4"] == "Kubie, Neurotic Distortion, 1961." and notes["5"] == "Kubie, p. 141."
    assert notes["3"].startswith("Faulkner") and "Kubie" not in notes["3"]


def test_footnotes_panel(window, notes_pdf, files):
    from PySide6.QtWidgets import QLabel, QPushButton

    from conftest import app, press

    def search():
        while panel.search_timer.isActive():
            app.processEvents()

    window.open_file(notes_pdf)
    panel = window.footnotes
    assert window.dockWidgetArea(panel) == Qt.DockWidgetArea.LeftDockWidgetArea  # under the contents
    press(window.view, Qt.Key.Key_F)
    assert panel.isVisible()
    search()
    assert [ref["mark"] for page, ref in panel.found] == ["1", "2", "3", "4", "5"]
    texts = [label.text() for label in panel.scroll.widget().findChildren(QLabel)]
    for text in ("Footnote 1", "away1", "It was fast.2", "Away means far.", "The hill is green.", "Five: a note the link points to."):
        assert text in texts
    [five] = [button for button in panel.scroll.widget().findChildren(QPushButton) if button.text() == "Page 2"]
    five.click()
    assert window.view._flash[0] == 1 and window.view.position()[0] == 1

    panel.swap.click()  # under the notes now, and it stays there
    assert window.dockWidgetArea(panel) == Qt.DockWidgetArea.RightDockWidgetArea
    assert panel.isVisible() and window.settings["footnotes_under"] == "notes"

    window.open_file(str(files / "mixed.pdf"))  # a new document is looked through again
    search()
    assert panel.status.text() == "No footnotes found."


def test_asterisks_at_the_text_size_are_markers(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 300), BODY.format(
        "The cat sat* on the mat. It was warm.** Then it left, *slowly*, and stopped * there."
    ))
    page.insert_htmlbox(pymupdf.Rect(72, 700, 520, 800), "".join([
        NOTE.format("* Sat means rested."),
        NOTE.format("** Warm as toast."),
    ]))
    path = str(tmp_path / "stars.pdf")
    pdf.save(path)
    document = Document(path)
    refs = document.footnotes(0)["refs"]
    about = sorted((ref["mark"], " ".join(words_in(document, 0, ref["region"]))) for ref in refs)
    assert about == [("*", "sat*"), ("*", "stopped"), ("**", "It was warm.**")]  # "*slowly*" is emphasis
    assert {ref["mark"]: document.note_for(0, ref)[2] for ref in refs} == {"*": "Sat means rested.", "**": "Warm as toast."}


def test_notes_sharing_a_block_lead_back_to_their_markers(tmp_path):
    """Several notes with raised numbers in one paragraph of small print: each
    note's number is the note's own, and leads back to its marker in the text."""
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 300), BODY.format("The fox ran away<sup>1</sup> from the dog. It was fast.<sup>2</sup>"))
    page.insert_htmlbox(pymupdf.Rect(72, 700, 520, 800), NOTE.format("<sup>1</sup> Away means far.<br><sup>2</sup> Fast as wind."))
    pdf.save(tmp_path / "shared.pdf")
    document = Document(str(tmp_path / "shared.pdf"))
    found = document.footnotes(0)
    assert {note["mark"]: note["text"] for note in found["notes"]} == {"1": "Away means far.", "2": "Fast as wind."}
    assert sorted(ref["mark"] for ref in found["refs"]) == ["1", "2"]  # the notes' own numbers are not markers
    for note in found["notes"]:
        [ref] = [ref for ref in found["refs"] if ref["mark"] == note["mark"]]
        page, boxes = document.ref_for(0, note)
        assert page == 0 and ref["box"] in boxes


def test_markers_at_the_text_size_and_numbers_that_are_none(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(pymupdf.Rect(72, 40, 520, 60), NOTE.format("2 A Running Header"))
    page.insert_htmlbox(pymupdf.Rect(72, 72, 520, 400), "".join([
        BODY.format("It holds for a priori truths.1 Then more follows, see the remarks<sup>i</sup> below."),
        BODY.format("The area is x<sup>2</sup> and half is <sup>1</sup>/2 of it."),
        BODY.format("* * *"),
        BODY.format("A new part begins here."),
    ]))
    page.insert_htmlbox(pymupdf.Rect(72, 620, 520, 800), "".join([
        NOTE.format("3 5 7 9 10 8 6 4 2"),  # a printer's line
        NOTE.format("155–60, 178–81 Begriffsschrift"),  # an index's page range
        NOTE.format("1 Mill’s logic is discussed later."),
        NOTE.format("<sup>i</sup> Vol. i. p. 729."),
    ]))
    pdf.save(tmp_path / "plain.pdf")
    document = Document(str(tmp_path / "plain.pdf"))
    found = document.footnotes(0)
    refs = sorted((ref["mark"], words_in(document, 0, ref["region"])[-1]) for ref in found["refs"])
    assert refs == [("1", "truths.1"), ("i", "remarksi")]
    assert sorted((note["mark"], note["text"]) for note in found["notes"]) == [
        ("1", "Mill’s logic is discussed later."), ("i", "Vol. i. p. 729."),
    ]
    for note in found["notes"]:
        assert document.ref_for(0, note)[0] == 0
