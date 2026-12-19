"""Side panels: the table of contents."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QDockWidget,
    QHeaderView,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

STAR, NO_STAR = "★", "☆"
STAR_COLOR, NO_STAR_COLOR = QColor("#e0a800"), QColor("#9a9a9a")
TARGET = Qt.ItemDataRole.UserRole  # (page, y) an item jumps to
KEY = Qt.ItemDataRole.UserRole + 1  # favourite key of a chapter item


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
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.status)
        layout.addWidget(self.tree)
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
        for entry in entries:
            level = entry[0]
            parent = parents[max(known for known in parents if known < level)]
            parents = {known: item for known, item in parents.items() if known < level}
            parents[level] = self.add(parent, entry, favourites)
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
