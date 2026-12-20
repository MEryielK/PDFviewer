"""Opening documents and rendering their pages with MuPDF (via PyMuPDF)."""

import os
import re
from collections import Counter, OrderedDict

import pymupdf
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

from . import footnotes

# Reflowable formats such as EPUB have no page size of their own: MuPDF lays
# them out into pages of this size (A5, in points) at this font size.
REFLOW_WIDTH = 420
REFLOW_HEIGHT = 595
REFLOW_FONT_SIZE = 11

# Parsed pages kept around so re-rendering a page (new tile, new zoom) is cheap.
DISPLAY_LIST_CACHE = 32

# Bookmarks some converters (calibre) add for every page: "page_12", "cover-0".
PAGE_BOOKMARK = re.compile(r"(page|cover)[\s_.-]*(\d+|[ivxlcdm]+)?([\s_.-]*\d+)?", re.IGNORECASE)

# Smart dark mode leaves pictures as they are, except one covering this much of
# the page or more: that is a scanned page, and it is inverted like text.
SCAN_AREA = 0.6


class PasswordRequired(Exception):
    """The document is encrypted and the password was missing or wrong."""


class Document:
    def __init__(self, path, password=None):
        doc = pymupdf.open(path)
        try:
            if doc.needs_pass and not doc.authenticate(password or ""):
                raise PasswordRequired(path)
            if doc.is_reflowable:
                doc.layout(width=REFLOW_WIDTH, height=REFLOW_HEIGHT, fontsize=REFLOW_FONT_SIZE)
            if doc.page_count == 0:
                raise ValueError("the document has no pages")
            # Page sizes in points, after rotation.
            self.page_sizes = [(page.rect.width, page.rect.height) for page in doc]
        except Exception:
            doc.close()
            raise
        self.path = path
        self.title = (doc.metadata or {}).get("title", "").strip() or os.path.splitext(os.path.basename(path))[0]
        self._doc = doc
        self._display_lists = OrderedDict()
        self._pictures = {}  # page index -> rects of its pictures, for smart dark mode
        self._words = {}  # page index -> its words, for selecting text
        self._footnotes = {}  # page index -> footnotes.analyse() of it
        self._body_size = None

    def render(self, index, scale, clip, dark=None):
        """Render the part of page `index` inside `clip` (x0, y0, x1, y1 in points)
        at `scale` pixels per point. `dark` is None, "flat" (invert every colour)
        or "smart" (invert all but the pictures).

        Returns (x, y, image): the image and its offset in pixels from the
        page's top-left corner.
        """
        matrix = pymupdf.Matrix(scale, scale)
        pix = self._display_list(index).get_pixmap(matrix=matrix, alpha=False, clip=pymupdf.Rect(clip))
        if dark:
            pictures = [(rect * matrix).irect & pix.irect for rect in self.pictures(index)] if dark == "smart" else []
            pictures = [rect for rect in pictures if not rect.is_empty]
            original = pymupdf.Pixmap(pix, 0) if pictures else None  # 0: a copy without alpha
            pix.invert_irect()
            for rect in pictures:
                pix.copy(original, rect)  # a copy back, not a second inversion, so overlaps stay right
        samples = pix.samples  # keep the buffer alive while QImage reads it
        image = QImage(samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888)
        # Convert once here so painting is a plain copy rather than a conversion.
        return pix.x, pix.y, image.convertToFormat(QImage.Format.Format_RGB32)

    def cover_png(self, size=512):
        """The top of the first page, cut square, as PNG bytes `size` px wide."""
        width, height = self.page_sizes[0]
        side = min(width, height)
        left = (width - side) / 2
        _, _, image = self.render(0, size / side, (left, 0, left + side, side))
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        return bytes(buffer.data())

    def pictures(self, index):
        """Rects in points of the pictures on page `index`, scans left out."""
        rects = self._pictures.get(index)
        if rects is None:
            page = self._doc[index]
            rects = [pymupdf.Rect(info["bbox"]) * page.rotation_matrix for info in page.get_image_info()]
            rects = [rect for rect in rects if abs(rect & page.rect) < SCAN_AREA * abs(page.rect)]
            self._pictures[index] = rects
        return rects

    def words(self, index):
        """Words of page `index` in reading order: [(x0, y0, x1, y1, text, block,
        line)], in points on the page as shown (turned pages included)."""
        words = self._words.get(index)
        if words is None:
            page = self._doc[index]
            words = []
            for x0, y0, x1, y1, text, block, line, _ in page.get_text("words"):
                rect = pymupdf.Rect(x0, y0, x1, y1) * page.rotation_matrix
                words.append((rect.x0, rect.y0, rect.x1, rect.y1, text, block, line))
            self._words[index] = words
        return words

    def footnotes(self, index):
        found = self._footnotes.get(index)
        if found is None:
            found = self._footnotes[index] = footnotes.analyse(self._doc[index], self.body_size())
        return found

    def text_in(self, index, boxes):
        """The words of page `index` whose middles lie in `boxes`."""
        return " ".join(
            word[4] for word in self.words(index)
            if any(x0 <= (word[0] + word[2]) / 2 <= x1 and y0 <= (word[1] + word[3]) / 2 <= y1 for x0, y0, x1, y1 in boxes)
        )

    def body_size(self):
        """The most common text size, from about 20 pages across the document."""
        if self._body_size is None:
            sizes = Counter()
            for index in range(0, len(self.page_sizes), max(1, len(self.page_sizes) // 20)):
                for text, size, _ in self.lines(index):
                    sizes[round(size, 1)] += len(text)
            self._body_size = sizes.most_common(1)[0][0] if sizes else 0
        return self._body_size

    def note_for(self, index, ref, pages=None):
        """(page, boxes, text) of the note a marker on page `index` points to, or
        None. Without a link, looks below the marker, then on up to `pages` later
        pages (default: all of them)."""
        if ref["target"]:
            page, y = ref["target"]
            for note in self.footnotes(page)["notes"]:
                if note["mark"] == ref["mark"] and note["y"] >= y - 12:
                    return page, note["area"], note["text"]
            return (page, *self._block_at(page, y, ref["mark"]))
        # shortcut: takes the first note with this mark after the marker, which is
        # wrong for endnotes gathered at the book's end and numbered per chapter.
        end = len(self.page_sizes) if pages is None else min(len(self.page_sizes), index + 1 + pages)
        for page in range(index, end):
            for note in self.footnotes(page)["notes"]:
                if note["mark"] == ref["mark"] and (page > index or note["y"] > ref["box"][1]):
                    return page, note["area"], note["text"]
        return None

    def ref_for(self, index, note):
        """(page, boxes) of the nearest marker before a note with the note's mark,
        or None."""
        for page in range(index, -1, -1):
            for ref in sorted(self.footnotes(page)["refs"], key=lambda ref: ref["box"][1], reverse=True):
                if ref["mark"] == note["mark"] and (page < index or ref["box"][1] < note["y"]):
                    return page, ref["region"] + [ref["box"]]
        return None

    def _block_at(self, index, y, mark):
        """(boxes, text) of the paragraph a link to y on page `index` means: the
        first one below y that starts with `mark`, else the first one below y."""
        # MuPDF puts EPUB link targets a page margin above the text, so the
        # paragraph that starts with the note's number is the surer guide.
        below = sorted(
            (y0, x0, x1, y1, " ".join(text.split()))
            for x0, y0, x1, y1, text, *_ in self._doc[index].get_text("blocks")
            if y0 >= y - 6 and text.strip()
        )
        for y0, x0, x1, y1, text in below:
            if re.match(rf"{re.escape(mark)}(?!\d)", text):
                return [(x0, y0, x1, y1)], text[len(mark):].lstrip(" .)")
        for y0, x0, x1, y1, text in below[:1]:
            return [(x0, y0, x1, y1)], text
        return [(0, y, self.page_sizes[index][0], y + 12)], ""

    def toc(self):
        """The document's own outline: [(level, title, page index, y in points)],
        without bookmarks that only mark pages."""
        entries = []
        for level, title, page, dest in self._doc.get_toc(simple=False):
            if 1 <= page <= self._doc.page_count and not PAGE_BOOKMARK.fullmatch(title.strip()):
                to = dest.get("to") if dest.get("kind") == pymupdf.LINK_GOTO else None
                entries.append((level, title.strip(), page - 1, max(0.0, to.y) if to else 0.0))
        return entries

    def lines(self, index):
        """Text lines of a page: [(text, font size, top y in points)], the size
        being that of most of the line's letters, not of a drop cap."""
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        lines = []
        for block in self._doc[index].get_text("dict", flags=flags)["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span["text"] for span in line["spans"]).strip()
                if text:
                    lines.append((text, footnotes.text_size(line["spans"]), line["bbox"][1]))
        return lines

    def close(self):
        self._display_lists.clear()
        self._doc.close()

    def _display_list(self, index):
        display_list = self._display_lists.get(index)
        if display_list is None:
            display_list = self._doc[index].get_displaylist()
            self._display_lists[index] = display_list
            if len(self._display_lists) > DISPLAY_LIST_CACHE:
                self._display_lists.popitem(last=False)
        else:
            self._display_lists.move_to_end(index)
        return display_list
