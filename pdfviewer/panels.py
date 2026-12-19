"""Side panels: the table of contents, and the notes on highlights."""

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
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

STAR, NO_STAR = "★", "☆"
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
            self.window.state.save()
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
            self.window.state.save()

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
