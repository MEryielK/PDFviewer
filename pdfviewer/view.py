"""The page view: every page in one continuous vertical strip.

Pages are rendered in square tiles of device pixels, so memory use depends on
the window size, not on the zoom level. Tiles just outside the window are
rendered ahead of time while the app is idle, so scrolling stays smooth.

Coordinates: "logical" pixels are Qt widget pixels; "device" pixels are real
screen pixels (logical * devicePixelRatio); page sizes are in points.
"""

import bisect
import html
import math
from collections import OrderedDict

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QKeySequence, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QApplication,
    QFrame,
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QToolTip,
)

from .footnotes import line_boxes

PAGE = QColor(255, 255, 255)
DARK_PAGE = QColor(0, 0, 0)  # white inverted
SELECTION = QColor(0, 120, 215, 90)
LIT, LIT_EDGE = QColor(80, 140, 255, 40), QColor(80, 140, 255, 150)  # what a click would follow
FLASH = QColor(255, 160, 0, 80)  # where a footnote jump landed
FLASH_MS = 1500
HIGHLIGHT_ALPHA = 110  # highlights are see-through, so the text stays readable
HINT = QColor(140, 140, 140)

GAP = 10                    # logical px between pages and around the strip
TILE = 512                  # device px
CACHE_BYTES = 256 << 20     # memory for rendered tiles, at least
MIN_ZOOM, MAX_ZOOM = 0.1, 10.0
ZOOM_STEP = 1.2
WHEEL_STEP = 40             # logical px per scroll step of the mouse wheel
BLUR_PAD = 6               # mirrored border around a picture to blur, in blur radii




class DocumentView(QAbstractScrollArea):
    highlight_clicked = Signal(object)  # a highlight dict, clicked without dragging

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.viewport().setMouseTracking(True)  # for notes shown on hover
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.document = None
        self._history = []       # positions to go back to, latest last
        self.zoom = 1.0          # logical px per point
        self.dark = None         # None, "flat" or "smart": see Document.render
        self.background = QColor(60, 60, 60)
        self.wallpaper = None    # QImage drawn behind the pages, at the window's top-left
        self.wallpaper_opacity = 1.0
        self._wallpaper_source = None  # (path, blur) the wallpaper was made from
        self.highlights = []     # the open document's highlights (see MainWindow.highlight)
        self.highlight_color = QColor(255, 213, 79, HIGHLIGHT_ALPHA)
        self.notes_on_hover = True
        self.footnote_preview = False  # show a footnote's text on hover
        self._lit = None         # (page, boxes) a click would follow
        self._flash = None       # (page, boxes) a footnote jump landed on
        self.selection = None    # ((page, word index), (page, word index)), in drag order
        self._press = None       # where the left button went down, while it is down
        self._anchor = None      # the word it went down on
        self.fit_width = True    # keep the page fitted to the window width on resize

        self._tops = []          # logical y of each page's top edge in the strip
        self._width = 0.0        # logical size of the strip, gaps included
        self._height = 0.0
        self._max_page_width = 0.0

        self._tiles = OrderedDict()   # (page, tx, ty) -> (x, y, QImage), least recent first
        self._tile_bytes = 0
        self._tile_scale = None       # device px per point the cached tiles were made at

        self._prefetch_timer = QTimer(self)
        self._prefetch_timer.setSingleShot(True)
        self._prefetch_timer.setInterval(0)
        self._prefetch_timer.timeout.connect(self._prefetch)

    # Public API ---------------------------------------------------------------

    def set_dark(self, dark):
        if dark != self.dark:
            self.dark = dark
            self._clear_tiles()
            self.viewport().update()

    def set_background(self, color, path, blur, opacity):
        """The colour around the pages, and an optional picture over it that
        stays put while the window is resized or scrolled."""
        self.background = QColor(color)
        self.wallpaper_opacity = opacity
        if (path, blur) != self._wallpaper_source:
            self._wallpaper_source = (path, blur)
            self.wallpaper = wallpaper(path, blur) if path else None
        self.viewport().update()

    def set_document(self, document):
        self.document = document
        self.fit_width = True
        self._history = []
        self.highlights = []
        self.selection = None
        self._lit = self._flash = None
        self._clear_tiles()
        self._tops = []
        self._width = self._height = 0.0
        if document:
            self._max_page_width = max(w for w, _ in document.page_sizes)
            self._layout(self._fit_zoom(0))
        else:
            self._update_scrollbars()
        self.verticalScrollBar().setValue(0)
        self._center_horizontally()
        self.viewport().update()

    def scroll_by(self, dx, dy):
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        h.setValue(h.value() + round(dx))
        v.setValue(v.value() + round(dy))

    def scroll_screens(self, count):
        """Scroll by `count` window heights, keeping a little overlap."""
        self.scroll_by(0, count * self.viewport().height() * 0.9)

    def go_to_start(self):
        self.verticalScrollBar().setValue(0)

    def go_to_end(self):
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())

    def zoom_in(self):
        self.zoom_by(ZOOM_STEP)

    def zoom_out(self):
        self.zoom_by(1 / ZOOM_STEP)

    def zoom_by(self, factor, pos=None):
        self.fit_width = False
        self.set_zoom(self.zoom * factor, pos)

    def fit_to_width(self):
        if self.document:
            self.fit_width = True
            self.set_zoom(self._fit_zoom(self.current_page()))
            self._center_horizontally()

    def set_zoom(self, zoom, pos=None):
        """Change the zoom, keeping the document point under `pos` (viewport
        coordinates, default: the centre) where it is."""
        if not self.document:
            return
        if pos is None:
            pos = QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
        point = self._point_at(pos)
        self._layout(zoom)
        self._show_point(point, pos)
        self.viewport().update()

    def position(self):
        """[page, y in points] at the top of the window, for saving."""
        index, _, y = self._point_at(QPointF(0, 0))
        return [index, round(y, 1)]

    def restore(self, position, zoom):
        """Return to a saved position and zoom (None zoom: fit width)."""
        if zoom:
            self.fit_width = False
            self.set_zoom(zoom)
        if position and 0 <= position[0] < len(self._tops):
            self.go_to(*position)

    def go_to(self, index, y=0):
        """Scroll so that point y (points) of page `index` is at the top of the window."""
        self.verticalScrollBar().setValue(round(self._tops[index] + y * self.zoom))

    def jump(self, index, y=0):
        """go_to, remembering where we were so back() can return."""
        self._history = self._history[-49:] + [self.position()]
        self.go_to(index, y)

    def back(self):
        if self._history:
            self.go_to(*self._history.pop())

    def set_highlight_color(self, color):
        self.highlight_color = QColor(color)
        self.highlight_color.setAlpha(HIGHLIGHT_ALPHA)
        self.viewport().update()

    def clear_selection(self):
        self.selection = None
        self.viewport().update()

    def selected_text(self):
        """The selected words, a space between words and a line break between lines."""
        text, last = "", None
        for page in self._selected_pages():
            for word in self._selected_words(page):
                line = (page, word[5], word[6])
                text += ("" if last is None else " " if line == last else "\n") + word[4]
                last = line
        return text

    def selection_boxes(self):
        """[[page, x0, y0, x1, y1]]: a box per selected line, in points."""
        return [
            [page] + [round(value, 2) for value in box]
            for page in self._selected_pages()
            for box in line_boxes(self._selected_words(page))
        ]

    def current_page(self):
        """Index of the page at the centre of the window."""
        return self._page_at(self.verticalScrollBar().value() + self.viewport().height() / 2)

    # Selection ----------------------------------------------------------------

    def _word_at(self, pos):
        """(page, word index) of the word nearest a viewport position, or None
        on a page without text."""
        index, x, y = self._point_at(pos)
        words = self.document.words(index)
        if not words:
            return None

        def distance(word):
            dx = max(word[0] - x, 0, x - word[2])
            dy = max(word[1] - y, 0, y - word[3])
            return dy * 4 + dx  # the right line matters more than the right column

        return index, min(range(len(words)), key=lambda i: distance(words[i]))

    def _selected_pages(self):
        if not self.selection:
            return range(0)
        start, end = sorted(self.selection)
        return range(start[0], end[0] + 1)

    def _selected_words(self, page):
        start, end = sorted(self.selection)
        words = self.document.words(page)
        return words[start[1] if page == start[0] else 0 : end[1] + 1 if page == end[0] else len(words)]

    def _highlight_at(self, pos):
        index, x, y = self._point_at(pos)
        for highlight in self.highlights:
            for page, x0, y0, x1, y1 in highlight["rects"]:
                if page == index and x0 <= x <= x1 and y0 <= y <= y1:
                    return highlight
        return None

    def _target_at(self, pos):
        """What a click at `pos` would follow: (page, boxes to light, kind, item)
        or None. Smallest first: a footnote's marker, a note's own marker, a
        highlight, a link, then the words a footnote is about."""
        index, x, y = self._point_at(pos)
        found = self.document.footnotes(index)

        def inside(box):
            return box[0] <= x <= box[2] and box[1] <= y <= box[3]

        for ref in found["refs"]:
            if inside(ref["box"]):
                return index, ref["region"] + [ref["box"]], "ref", ref
        for note in found["notes"]:
            if inside(note["box"]):
                return index, [note["box"]], "note", note
        highlight = self._highlight_at(pos)
        if highlight:
            return index, None, "highlight", highlight
        for link in found["links"]:
            if inside(link["box"]):
                return index, [link["box"]], "link", link
        for ref in found["refs"]:  # smallest region first
            if any(inside(box) for box in ref["region"]):
                return index, ref["region"] + [ref["box"]], "ref", ref
        return None

    def _tip(self, target):
        """Hover text for a target, or ""."""
        if target is None:
            return ""
        index, _, kind, item = target
        if kind == "highlight" and self.notes_on_hover:
            text = f"<b>{html.escape(item['title'])}</b>" if item["title"] else ""
            if item["notes"]:
                text += ("<br>" if text else "") + html.escape(item["notes"]).replace("\n", "<br>")
            return text
        if kind == "ref" and self.footnote_preview:
            note = self.document.note_for(index, item, pages=2)  # a short look: this runs on every move
            return html.escape(note[2]) if note else ""
        return ""

    def _follow(self, target):
        index, _, kind, item = target
        if kind == "highlight":
            self.highlight_clicked.emit(item)
            return
        if kind == "link":
            page, y = item["target"]
            self.jump(page, max(0.0, y - 24))
            return
        found = self.document.note_for(index, item) if kind == "ref" else self.document.ref_for(index, item)
        if found is None:
            what = "note" if kind == "ref" else "mark in the text"
            QToolTip.showText(QCursor.pos(), f"No {what} {item['mark']} found", self.viewport())
            return
        self.flash(*found[:2])

    def flash(self, page, boxes):
        """Jump to boxes on a page and light them up for a moment."""
        self.jump(page, max(0.0, min(box[1] for box in boxes) - 24))
        flash = self._flash = (page, boxes)
        QTimer.singleShot(FLASH_MS, lambda: self._end_flash(flash))
        self.viewport().update()

    def _end_flash(self, flash):
        if self._flash is flash:
            self._flash = None
            self.viewport().update()

    def mousePressEvent(self, event):
        if self.document and event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position()
            self._anchor = self._word_at(self._press)
            self.clear_selection()

    def mouseMoveEvent(self, event):
        pos = event.position()
        # shortcut: no autoscroll when dragging past the window's edge (use the
        # wheel mid-drag); add a timer-driven scroll if long selections are common.
        if self._press is not None:
            far = (pos - self._press).manhattanLength() >= QApplication.startDragDistance()
            end = self._word_at(pos) if self.selection or far else None
            if self._anchor and end:
                self.selection = (self._anchor, end)
                self.viewport().update()
        elif self.document:
            target = self._target_at(pos)
            lit = target[:2] if target and target[1] else None
            if lit != self._lit:
                self._lit = lit
                self.viewport().update()
            if target:
                self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.viewport().unsetCursor()
            tip = self._tip(target)
            if tip:
                QToolTip.showText(event.globalPosition().toPoint(), tip, self.viewport())
            else:
                QToolTip.hideText()

    def leaveEvent(self, event):
        if self._lit:
            self._lit = None
            self.viewport().update()

    def mouseReleaseEvent(self, event):
        if self._press is None or event.button() != Qt.MouseButton.LeftButton:
            return
        self._press = None
        if self.selection is None:  # a click, not a drag
            target = self._target_at(event.position())
            if target:
                self._follow(target)

    # Layout -------------------------------------------------------------------

    def _layout(self, zoom):
        self.zoom = min(max(zoom, MIN_ZOOM), MAX_ZOOM)
        self._tops = []
        y = GAP
        for _, h in self.document.page_sizes:
            self._tops.append(y)
            y += h * self.zoom + GAP
        self._height = y
        self._width = self._max_page_width * self.zoom + 2 * GAP
        self._update_scrollbars()

    def _update_scrollbars(self):
        size = self.viewport().size()
        for bar, content, visible in (
            (self.verticalScrollBar(), self._height, size.height()),
            (self.horizontalScrollBar(), self._width, size.width()),
        ):
            bar.setRange(0, max(0, math.ceil(content - visible)))
            bar.setPageStep(visible)
            bar.setSingleStep(WHEEL_STEP)

    def _fit_zoom(self, index):
        available = max(1, self.viewport().width() - 2 * GAP)
        return available / self.document.page_sizes[index][0]

    def _center_horizontally(self):
        # Pages share a centre line: when some page is wider than the window,
        # centring the view is what makes the fitted page fully visible.
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().maximum() // 2)

    def _origin_x(self):
        """Logical x of the strip's left edge in viewport coordinates."""
        free = self.viewport().width() - self._width
        return free / 2 if free > 0 else -self.horizontalScrollBar().value()

    def _page_x(self, index):
        """Logical x of a page's left edge within the strip (pages are centred)."""
        return (self._width - self.document.page_sizes[index][0] * self.zoom) / 2

    def _page_at(self, y):
        """Index of the page at strip y (a gap counts as the page above it)."""
        return max(0, bisect.bisect_right(self._tops, y) - 1)

    def _point_at(self, pos):
        """The document point (page, x, y in points) at a viewport position."""
        y = self.verticalScrollBar().value() + pos.y()
        index = self._page_at(y)
        x = pos.x() - self._origin_x() - self._page_x(index)
        return index, x / self.zoom, (y - self._tops[index]) / self.zoom

    def _show_point(self, point, pos):
        """Scroll so that a document point lands at a viewport position."""
        index, x, y = point
        self.verticalScrollBar().setValue(round(self._tops[index] + y * self.zoom - pos.y()))
        self.horizontalScrollBar().setValue(round(self._page_x(index) + x * self.zoom - pos.x()))

    # Events -------------------------------------------------------------------

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.document:
            zoom = self._fit_zoom(self.current_page()) if self.fit_width else self.zoom
            self.set_zoom(zoom, QPointF(self.viewport().width() / 2, 0))
        else:
            self._update_scrollbars()

    def wheelEvent(self, event):
        modifiers = event.modifiers()
        delta = event.angleDelta()
        if self.document and modifiers & Qt.KeyboardModifier.ControlModifier:
            steps = delta.y() / 120
            if steps:
                self.zoom_by(ZOOM_STEP ** steps, event.position())
            event.accept()
        elif modifiers & Qt.KeyboardModifier.ShiftModifier:
            # Sideways. Some systems already turn Shift+wheel into a horizontal delta.
            steps = (delta.x() or delta.y()) / 120
            self.scroll_by(-steps * WHEEL_STEP * QApplication.wheelScrollLines(), 0)
            event.accept()
        else:
            super().wheelEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self.viewport())
        painter.fillRect(self.viewport().rect(), self.background)
        dpr = self.viewport().devicePixelRatioF()
        if self.wallpaper is not None:
            # Pinned to the window's corner: bars and panels cover it, never move it.
            corner = self.viewport().mapTo(self.window(), QPoint(0, 0))
            painter.save()
            painter.scale(1 / dpr, 1 / dpr)  # one picture pixel per screen pixel
            painter.setOpacity(self.wallpaper_opacity)
            painter.drawImage(round(-corner.x() * dpr), round(-corner.y() * dpr), self.wallpaper)
            painter.restore()
        if not self.document:
            painter.setPen(HINT)
            painter.drawText(
                self.viewport().rect(),
                Qt.AlignmentFlag.AlignCenter,
                # NativeText says ⌘O on macOS, where Qt maps Ctrl to the Command key.
                QKeySequence("Ctrl+O").toString(QKeySequence.SequenceFormat.NativeText)
                + " to open a file, or drop one here",
            )
            return

        self._sync_scale()
        painter.scale(1 / dpr, 1 / dpr)  # draw in device pixels: tiles map 1:1, no blur
        height = self.viewport().height()
        for _, rect in self._pages(0, height):
            painter.fillRect(rect, DARK_PAGE if self.dark else PAGE)
        for index, tx, ty, rect in self._tiles_in(0, height):
            x, y, image = self._tile(index, tx, ty)
            painter.drawImage(rect.left() + x, rect.top() + y, image)
        self._paint_marks(painter, height)
        painter.end()
        self._prefetch_timer.start()

    def _paint_marks(self, painter, height):
        """Highlights, the selection and lit-up footnotes over the visible pages."""
        dpr = self.viewport().devicePixelRatioF()
        scale = self.zoom * dpr
        selected = self._selected_pages()
        for index, page in self._pages(0, height):
            def rect(box):
                x0, y0, x1, y1 = box
                return QRectF(page.left() + x0 * scale, page.top() + y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale)

            boxes = [(box, self.highlight_color) for h in self.highlights for p, *box in h["rects"] if p == index]
            if index in selected:
                boxes += [(box, SELECTION) for box in line_boxes(self._selected_words(index))]
            for box, color in boxes:
                painter.fillRect(rect(box), color)
            for marks, fill, edge in ((self._lit, LIT, LIT_EDGE), (self._flash, FLASH, FLASH)):
                if marks and marks[0] == index:
                    painter.setPen(edge)
                    painter.setBrush(fill)
                    for box in marks[1]:  # a little bigger than the text, like a button
                        painter.drawRoundedRect(rect(box).adjusted(-2 * dpr, -dpr, 2 * dpr, dpr), 3 * dpr, 3 * dpr)

    # Tiles --------------------------------------------------------------------

    def _pages(self, y0, y1):
        """(index, device rect in the viewport) of each page that overlaps the
        logical viewport rows y0..y1."""
        dpr = self.viewport().devicePixelRatioF()
        top = self.verticalScrollBar().value()
        left = self._origin_x()
        index = self._page_at(top + y0)
        while index < len(self._tops) and self._tops[index] - top < y1:
            w, h = self.document.page_sizes[index]
            x = left + self._page_x(index)
            y = self._tops[index] - top
            if y + h * self.zoom > y0:
                yield index, QRect(
                    round(x * dpr), round(y * dpr),
                    round(w * self.zoom * dpr), round(h * self.zoom * dpr),
                )
            index += 1

    def _tiles_in(self, y0, y1):
        """(index, tx, ty, page device rect) of each tile that overlaps the
        logical viewport rows y0..y1."""
        dpr = self.viewport().devicePixelRatioF()
        area = QRect(
            0, math.floor(y0 * dpr),
            math.ceil(self.viewport().width() * dpr), math.ceil((y1 - y0) * dpr),
        )
        for index, page in self._pages(y0, y1):
            part = page.intersected(area)
            if part.isEmpty():
                continue
            for ty in range((part.top() - page.top()) // TILE, (part.bottom() - page.top()) // TILE + 1):
                for tx in range((part.left() - page.left()) // TILE, (part.right() - page.left()) // TILE + 1):
                    yield index, tx, ty, page

    def _tile(self, index, tx, ty):
        key = (index, tx, ty)
        tile = self._tiles.get(key)
        if tile is not None:
            self._tiles.move_to_end(key)
            return tile
        scale = self._tile_scale
        w, h = self.document.page_sizes[index]
        clip = (
            tx * TILE / scale, ty * TILE / scale,
            min(w, (tx + 1) * TILE / scale), min(h, (ty + 1) * TILE / scale),
        )
        tile = self.document.render(index, scale, clip, self.dark)
        self._tiles[key] = tile
        self._tile_bytes += tile[2].sizeInBytes()
        budget = self._cache_budget()
        while self._tile_bytes > budget and len(self._tiles) > 1:
            _, old = self._tiles.popitem(last=False)
            self._tile_bytes -= old[2].sizeInBytes()
        return tile

    def _cache_budget(self):
        # Room for three screens of 4-byte pixels (the window and one above and
        # below it), doubled for tiles that stick out past them, so prefetching
        # never evicts what it just rendered.
        dpr = self.viewport().devicePixelRatioF()
        size = self.viewport().size()
        return max(CACHE_BYTES, 3 * 2 * 4 * size.width() * size.height() * dpr * dpr)

    def _sync_scale(self):
        """Drop the cached tiles if the zoom or the screen's pixel ratio changed."""
        scale = self.zoom * self.viewport().devicePixelRatioF()
        if scale != self._tile_scale:
            self._clear_tiles()
            self._tile_scale = scale

    def _clear_tiles(self):
        self._tiles.clear()
        self._tile_bytes = 0

    def _prefetch(self):
        """Render one missing tile of the screen below or above the window, then
        come back for the next one, so input is never blocked for long."""
        if not self.document:
            return
        self._sync_scale()
        height = self.viewport().height()
        for y0, y1 in ((height, 2 * height), (-height, 0)):
            for index, tx, ty, _ in self._tiles_in(y0, y1):
                if (index, tx, ty) not in self._tiles:
                    self._tile(index, tx, ty)
                    self._prefetch_timer.start()
                    return


def wallpaper(path, blur):
    """The picture at `path`, cut to the largest screen, blurred by `blur` px.
    None if it cannot be read."""
    image = QImage(path)
    if image.isNull():
        return None
    # Only the top-left part can ever show: keep that much.
    width = max(round(s.geometry().width() * s.devicePixelRatio()) for s in QApplication.screens())
    height = max(round(s.geometry().height() * s.devicePixelRatio()) for s in QApplication.screens())
    image = image.copy(0, 0, min(image.width(), width), min(image.height(), height))
    if blur <= 0:
        return image
    # Surround the picture with mirror images of itself, so the blur has no
    # empty edge to fade into, then blur and cut the middle back out.
    w, h = image.width(), image.height()
    pad = min(BLUR_PAD * blur, w, h)  # Qt's blur has a long tail: a narrower border shows as a dark rim
    padded = QImage(w + 2 * pad, h + 2 * pad, QImage.Format.Format_ARGB32_Premultiplied)
    padded.fill(Qt.GlobalColor.transparent)
    painter = QPainter(padded)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            flip = QTransform.fromScale(-1 if dx else 1, -1 if dy else 1)
            painter.drawImage(pad + dx * w, pad + dy * h, image.transformed(flip))
    painter.end()
    item = QGraphicsPixmapItem(QPixmap.fromImage(padded))
    item.setGraphicsEffect(QGraphicsBlurEffect(blurRadius=blur, blurHints=QGraphicsBlurEffect.BlurHint.QualityHint))
    scene = QGraphicsScene()
    scene.addItem(item)
    out = QImage(padded.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    scene.render(painter, QRectF(out.rect()), QRectF(padded.rect()))
    painter.end()
    return out.copy(pad, pad, w, h)
