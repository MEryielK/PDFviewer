"""Side panels: the table of contents, the notes on highlights, and the footnotes."""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

STAR, NO_STAR = "★", "☆"
FOOTNOTE_COLOR = "#508cff"  # the blue footnotes light up in on the page
EXCERPT = 160  # characters of the words a footnote is about
STAR_COLOR, NO_STAR_COLOR = QColor("#e0a800"), QColor("#9a9a9a")
TARGET = Qt.ItemDataRole.UserRole  # (page, y) an item jumps to
KEY = Qt.ItemDataRole.UserRole + 1  # favourite key of a chapter item


def highlight_target(highlight):
    """(page, y in points) where a highlight starts."""
    page, _, y, *_ = highlight["rects"][0]
    return page, y


def favourite_key(entry):
    level, title, page, _ = entry
    return f"{level}|{page}|{title}"


class ContentsPanel(QDockWidget):
    """The chapters as an indented tree, each with its page and a star.
    Starred chapters are also listed in a Favourites group at the top."""

    def __init__(self, window):
        super().__init__("Contents", window)
        self.window = window
        self.setObjectName("contents")
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setContentsMargins(6, 4, 6, 4)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(18)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemClicked.connect(self.clicked)
        self.show_highlights = QCheckBox("Show highlights")
        self.show_highlights.setToolTip("Highlights marked “In contents” in the notes")
        self.show_highlights.setContentsMargins(6, 0, 6, 4)
        self.show_highlights.toggled.connect(lambda on: window.set_setting("highlights_in_contents", on))
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.status)
        layout.addWidget(self.tree)
        layout.addWidget(self.show_highlights)
        self.setWidget(box)

    def set_status(self, text):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    def refresh(self):
        scroll = self.tree.verticalScrollBar().value()
        self.tree.clear()
        entries = self.window.entries
        favourites = set(self.window.state.get("favourites", [])) if self.window.state else set()
        starred = [entry for entry in entries if favourite_key(entry) in favourites]
        if starred:
            group = QTreeWidgetItem(self.tree, ["Favourites"])
            font = QFont(group.font(0))
            font.setBold(True)
            group.setFont(0, font)
            for entry in starred:
                self.add(group, entry, favourites)
        parents = {0: self.tree.invisibleRootItem()}  # level -> latest item at that level
        chapters = []  # ((page, y), item) in document order
        for entry in entries:
            level = entry[0]
            parent = parents[max(known for known in parents if known < level)]
            parents = {known: item for known, item in parents.items() if known < level}
            parents[level] = self.add(parent, entry, favourites)
            chapters.append(((entry[2], entry[3]), parents[level]))
        self.show_highlights.blockSignals(True)
        self.show_highlights.setChecked(self.window.settings["highlights_in_contents"])
        self.show_highlights.blockSignals(False)
        if self.window.settings["highlights_in_contents"] and self.window.state:
            for highlight in self.window.state.get("highlights", []):
                if highlight["in_contents"]:
                    self.add_highlight(highlight, chapters)
        self.tree.expandAll()
        self.tree.verticalScrollBar().setValue(scroll)

    def add(self, parent, entry, favourites):
        _, title, page, y = entry
        key = favourite_key(entry)
        starred = key in favourites
        item = QTreeWidgetItem(parent, [title, str(page + 1), STAR if starred else NO_STAR])
        item.setData(0, TARGET, (page, y))
        item.setData(0, KEY, key)
        item.setToolTip(0, title)
        item.setToolTip(2, "Remove from favourites" if starred else "Add to favourites")
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        item.setForeground(1, NO_STAR_COLOR)
        item.setForeground(2, STAR_COLOR if starred else NO_STAR_COLOR)
        return item

    def add_highlight(self, highlight, chapters):
        """List a highlight under the chapter it is in, by its title and page."""
        target = highlight_target(highlight)
        parent = self.tree.invisibleRootItem()
        for start, item in chapters:
            if start <= target:
                parent = item
        title = highlight["title"] or highlight["text"].replace("\n", " ")
        item = QTreeWidgetItem(parent, [title, str(target[0] + 1), ""])
        font = QFont(item.font(0))
        font.setItalic(True)
        item.setFont(0, font)
        item.setData(0, TARGET, target)
        item.setToolTip(0, title)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        item.setForeground(1, NO_STAR_COLOR)

    def clicked(self, item, column):
        key, target = item.data(0, KEY), item.data(0, TARGET)
        if column == 2 and key:
            favourites = self.window.state.setdefault("favourites", [])
            favourites.remove(key) if key in favourites else favourites.append(key)
            self.window.state.save("favourites")
            QTimer.singleShot(0, self.refresh)  # not now: Qt still uses the clicked item
        elif target:
            page, y = target
            self.window.view.jump(page, max(0.0, y - 12))  # a little room above the heading
            self.window.view.setFocus()


class NotesPanel(QDockWidget):
    """One entry per highlight: a title, the highlighted text under it, notes in
    smaller text, and its page, which jumps there."""

    def __init__(self, window):
        super().__init__("Notes", window)
        self.window = window
        self.color = None  # highlight colour the entries were drawn with
        self.entries = {}  # id(highlight) -> (frame, title edit)
        self.setObjectName("notes")
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.save_timer = QTimer(self, singleShot=True, interval=800, timeout=self.save)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidget(self.scroll)

    def highlights(self):
        return self.window.state.get("highlights", []) if self.window.state else []

    def refresh(self):
        self.entries = {}
        box = QWidget()
        layout = QVBoxLayout(box)
        for highlight in self.highlights():
            layout.addWidget(self.entry(highlight))
        if not self.highlights():
            empty = QLabel(f"Select text and press {self.window.key_text('highlight')} to highlight it.")
            empty.setWordWrap(True)
            layout.addWidget(empty)
        layout.addStretch()
        self.scroll.setWidget(box)  # deletes the old entries

    def entry(self, highlight):
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)  # no taller than its text
        layout = QVBoxLayout(frame)
        title = QLineEdit(highlight["title"])
        title.setPlaceholderText("Title")
        font = QFont(title.font())
        font.setBold(True)
        title.setFont(font)
        title.textEdited.connect(lambda text: self.edit(highlight, "title", text))
        title.editingFinished.connect(lambda: highlight["in_contents"] and self.window.contents.refresh())
        text = QLabel(highlight["text"])
        text.setWordWrap(True)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        text.setStyleSheet(f"border-style: solid; border-color: {self.color}; border-width: 0 0 0 3px; padding-left: 6px;")
        notes = QPlainTextEdit(highlight["notes"])
        notes.setPlaceholderText("Notes")
        font = QFont(notes.font())
        font.setPointSizeF(font.pointSizeF() * 0.9)
        notes.setFont(font)
        notes.setFixedHeight(notes.fontMetrics().lineSpacing() * 4 + 12)
        notes.textChanged.connect(lambda: self.edit(highlight, "notes", notes.toPlainText()))
        page = QPushButton(f"Page {highlight_target(highlight)[0] + 1}")
        page.setToolTip("Go to the highlight")
        page.clicked.connect(lambda: self.jump(highlight))
        contents = QCheckBox("In contents")
        contents.setToolTip("List this highlight in the contents, by its title and page")
        contents.setChecked(highlight["in_contents"])
        contents.toggled.connect(lambda on: self.set_in_contents(highlight, on))
        delete = QPushButton("Delete")
        delete.clicked.connect(lambda: self.delete(highlight))
        row = QHBoxLayout()
        row.addWidget(page)
        row.addStretch()
        row.addWidget(contents)
        row.addWidget(delete)
        layout.addWidget(title)
        layout.addWidget(text)
        layout.addWidget(notes)
        layout.addLayout(row)
        self.entries[id(highlight)] = (frame, title)
        return frame

    def edit(self, highlight, key, value):
        highlight[key] = value
        self.save_timer.start()  # save once typing pauses, not on every key

    def save(self):
        if self.window.state is not None:
            self.window.state.save("highlights")

    def jump(self, highlight):
        page, y = highlight_target(highlight)
        self.window.view.jump(page, max(0.0, y - 24))
        self.window.view.setFocus()

    def set_in_contents(self, highlight, on):
        highlight["in_contents"] = on
        self.save()
        self.window.contents.refresh()

    def delete(self, highlight):
        if highlight["title"] or highlight["notes"]:
            answer = QMessageBox.question(self, "Delete highlight", "Delete this highlight and its notes?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.highlights().remove(highlight)
        self.save()
        self.window.highlights_changed()

    def show_highlight(self, highlight):
        """Open the panel at a highlight's entry, ready to type its title."""
        self.show()
        frame, title = self.entries[id(highlight)]
        QTimer.singleShot(0, lambda: self.scroll.ensureWidgetVisible(frame))  # once laid out
        title.setFocus()


class FootnotesPanel(QDockWidget):
    """Every footnote in the document, laid out like the notes: its number and
    page, the words it is about, and the note in smaller text. It sits under
    the contents or under the notes; a button swaps."""

    def __init__(self, window):
        super().__init__("Footnotes", window)
        self.window = window
        self.page = 0  # next page to look through
        self.found = []  # (page, ref) in document order
        self.setObjectName("footnotes")
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.search_timer = QTimer(self, interval=0, timeout=self.search_step)
        self.status = QLabel()
        self.swap = QToolButton(text="⇄")
        self.swap.setAutoRaise(True)
        self.swap.clicked.connect(self.move_over)
        top = QHBoxLayout()
        top.setContentsMargins(6, 2, 2, 0)
        top.addWidget(self.status, 1)
        top.addWidget(self.swap)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # entries wrap instead
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addWidget(self.scroll)
        self.setWidget(box)
        self.visibilityChanged.connect(self.shown)

    def above(self):
        """The panel this one sits under."""
        return self.window.notes if self.window.settings["footnotes_under"] == "notes" else self.window.contents

    def place(self):
        """Stack the panel under the contents or under the notes, as set."""
        window, above = self.window, self.above()
        shown = self.isVisible()
        window.addDockWidget(window.dockWidgetArea(above), self)
        window.splitDockWidget(above, self, Qt.Orientation.Vertical)
        self.setVisible(shown)
        QTimer.singleShot(0, self.fit)  # once the docks are laid out
        self.swap.setToolTip("Move under the " + ("contents" if above is window.notes else "notes"))

    def shown(self, shown):
        if shown:
            self.search()
            QTimer.singleShot(0, self.fit)

    def fit(self):
        """Share the side evenly with the panel above, if that left this one squashed."""
        window, above = self.window, self.above()
        if above.isVisible() and self.isVisible() and self.height() < window.height() // 3:
            half = window.height() // 2
            window.resizeDocks([above, self], [half, half], Qt.Orientation.Vertical)

    def move_over(self):
        side = self.window.settings["footnotes_under"]
        self.window.set_setting("footnotes_under", "contents" if side == "notes" else "notes")
        self.place()

    def reset(self):
        """Forget the last document's footnotes; look again once shown."""
        self.search_timer.stop()
        self.page, self.found = 0, []
        self.status.clear()
        self.scroll.setWidget(QWidget())
        if self.isVisible():
            self.search()

    def search(self):
        document = self.window.document
        if document and self.page < len(document.page_sizes) and not self.search_timer.isActive():
            self.search_timer.start()

    def search_step(self, seconds=0.03):
        """Look through pages for about `seconds`, so the window stays responsive."""
        document = self.window.document
        end = time.monotonic() + seconds
        while self.page < len(document.page_sizes) and time.monotonic() < end:
            refs = sorted(document.footnotes(self.page)["refs"], key=lambda ref: (ref["box"][1], ref["box"][0]))
            self.found += [(self.page, ref) for ref in refs]
            self.page += 1
        if self.page < len(document.page_sizes):
            self.status.setText(f"Finding footnotes… {self.page / len(document.page_sizes):.0%}")
            return
        self.search_timer.stop()
        self.refresh()

    def refresh(self):
        document = self.window.document
        self.status.setText(f"{len(self.found)} footnotes" if self.found else "No footnotes found.")
        box = QWidget()
        layout = QVBoxLayout(box)
        # shortcut: notes are matched all at once here (about 1 s for 90 footnotes); go page by page if books with thousands stall.
        for page, ref in self.found:
            layout.addWidget(self.entry(document, page, ref))
        layout.addStretch()
        self.scroll.setWidget(box)
        # The side gets as wide as an entry needs, so nothing is cut off.
        self.scroll.setMinimumWidth(box.minimumSizeHint().width() + self.scroll.verticalScrollBar().sizeHint().width())

    def entry(self, document, page, ref):
        frame = QFrame()
        frame.setFrameShape(QFrame.Shape.StyledPanel)
        frame.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(frame)
        title = QLabel(f"Footnote {ref['mark']}")
        font = QFont(title.font())
        font.setBold(True)
        title.setFont(font)
        go = QPushButton(f"Page {page + 1}")
        go.setToolTip("Go to the footnote's mark in the text")
        go.clicked.connect(lambda: self.jump(page, ref))
        row = QHBoxLayout()
        row.addWidget(title)
        row.addStretch()
        row.addWidget(go)
        about = document.text_in(page, ref["region"])
        if len(about) > EXCERPT:
            about = "…" + about[-EXCERPT:].split(" ", 1)[-1]  # the end, where the mark is
        quote = QLabel(about)
        quote.setWordWrap(True)
        quote.setMinimumWidth(60)  # a wrapping label asks to be wide; let it wrap in a narrow panel
        quote.setStyleSheet(f"border-style: solid; border-color: {FOOTNOTE_COLOR}; border-width: 0 0 0 3px; padding-left: 6px;")
        note = document.note_for(page, ref)
        text = QLabel(note[2] if note else "Its note was not found.")
        text.setWordWrap(True)
        text.setMinimumWidth(60)
        text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        font = QFont(text.font())
        font.setPointSizeF(font.pointSizeF() * 0.9)
        font.setItalic(note is None)
        text.setFont(font)
        layout.addLayout(row)
        layout.addWidget(quote)
        layout.addWidget(text)
        return frame

    def jump(self, page, ref):
        self.window.view.flash(page, ref["region"] + [ref["box"]])
        self.window.view.setFocus()
