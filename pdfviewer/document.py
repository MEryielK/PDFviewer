"""Opening documents and rendering their pages with MuPDF (via PyMuPDF)."""

from collections import OrderedDict

import pymupdf
from PySide6.QtGui import QImage

# Reflowable formats such as EPUB have no page size of their own: MuPDF lays
# them out into pages of this size (A5, in points) at this font size.
REFLOW_WIDTH = 420
REFLOW_HEIGHT = 595
REFLOW_FONT_SIZE = 11

# Parsed pages kept around so re-rendering a page (new tile, new zoom) is cheap.
DISPLAY_LIST_CACHE = 32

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
        self._doc = doc
        self._display_lists = OrderedDict()
        self._pictures = {}  # page index -> rects of its pictures, for smart dark mode
        self._words = {}  # page index -> its words, for selecting text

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

    def toc(self):
        """The document's own outline: [(level, title, page index, y in points)]."""
        entries = []
        for level, title, page, dest in self._doc.get_toc(simple=False):
            if 1 <= page <= self._doc.page_count:
                to = dest.get("to") if dest.get("kind") == pymupdf.LINK_GOTO else None
                entries.append((level, title.strip(), page - 1, max(0.0, to.y) if to else 0.0))
        return entries

    def lines(self, index):
        """Text lines of a page: [(text, font size, top y in points)]."""
        flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
        lines = []
        for block in self._doc[index].get_text("dict", flags=flags)["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span["text"] for span in line["spans"]).strip()
                if text:
                    lines.append((text, max(span["size"] for span in line["spans"]), line["bbox"][1]))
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
