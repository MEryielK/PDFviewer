"""The Options and Controls dialogs. Both change settings live: no OK button."""

import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QColorDialog,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

PORTABLE = QKeySequence.SequenceFormat.PortableText
NATIVE = QKeySequence.SequenceFormat.NativeText


def portable(key):
    """One spelling per key, so "ctrl+o" and "Ctrl+O" compare equal."""
    return QKeySequence(key).toString(PORTABLE)


def native(keys):
    return ", ".join(QKeySequence(key).toString(NATIVE) for key in keys)


class OptionsDialog(QDialog):
    def __init__(self, window, status_fields, discord_fields):
        super().__init__(window)
        self.window = window
        self.setWindowTitle("Options")
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(False)  # the dialog widens to show every tab
        general = self.tab("General")
        self.check(general, "Show the top and bottom bars", "show_bars")
        self.check(general, "Show a footnote when hovering the words it is about", "footnote_preview")
        bottom = self.tab("Bottom bar")
        self.fields(bottom, "status_fields", status_fields)
        self.check(bottom, "Reading timer", "show_timer")
        look = self.tab("Appearance")
        self.check(look, "Dark mode", "dark_mode")
        self.check(look, "Keep pictures in their own colours in dark mode", "smart_dark")
        self.color_buttons = {}
        self.color_row(look, "Background colour", "background")
        self.image_label = QLabel()
        choose = QPushButton("Choose…")
        choose.clicked.connect(self.choose_image)
        remove = QPushButton("None")
        remove.clicked.connect(lambda: self.set("background_image", ""))
        row = QHBoxLayout()
        row.addWidget(self.image_label, 1)
        row.addWidget(choose)
        row.addWidget(remove)
        look.addRow("Background picture", row)
        look.addRow("Blur", self.slider("background_blur", 40))
        look.addRow("Opacity", self.slider("background_opacity", 100))
        notes = self.tab("Highlights")
        self.color_row(notes, "Highlight colour", "highlight_color")
        self.check(notes, "Show my notes when hovering a highlight", "notes_on_hover")
        self.check(notes, "List highlights marked “In contents” in the contents", "highlights_in_contents")
        discord = self.tab("Discord")
        self.check(discord, "Show what I'm reading on my Discord profile", "discord")
        note = QLabel("Needs the Discord app running on this computer. Shows:")
        note.setWordWrap(True)
        discord.addRow(note)
        self.fields(discord, "discord_fields", discord_fields)
        self.check(discord, "Cover picture from the top of the first page", "discord_cover")
        warning = QLabel(
            "Discord only shows pictures from the web, so the cover is uploaded to "
            "litterbox.catbox.moe. Anyone with its address can see it for 3 days."
        )
        warning.setWordWrap(True)
        discord.addRow(warning)
        self.show_values()
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.tabs)
        layout.addWidget(close)

    def tab(self, title):
        page = QWidget()
        form = QFormLayout(page)
        self.tabs.addTab(page, title)
        return form

    def check(self, form, text, key):
        box = QCheckBox(text)
        box.setChecked(self.window.settings[key])
        box.toggled.connect(lambda on: self.set(key, on))
        form.addRow(box)
        return box

    def slider(self, key, maximum):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, maximum)
        slider.setValue(self.window.settings[key])
        slider.setTracking(False)  # apply on release: blurring a big picture takes a moment
        slider.valueChanged.connect(lambda value: self.set(key, value))
        return slider

    def color_row(self, form, text, key):
        button = QPushButton()
        button.clicked.connect(lambda: self.choose_color(key, text))
        form.addRow(text, button)
        self.color_buttons[key] = button

    def set(self, key, value):
        self.window.set_setting(key, value)
        self.show_values()

    def show_values(self):
        for key, button in self.color_buttons.items():
            color = QColor(self.window.settings[key])
            swatch = QPixmap(16, 16)
            swatch.fill(color)
            button.setIcon(swatch)
            button.setText(color.name())
        path = self.window.settings["background_image"]
        self.image_label.setText(os.path.basename(path) if path else "None")
        self.image_label.setToolTip(path)

    def choose_color(self, key, title):
        color = QColorDialog.getColor(QColor(self.window.settings[key]), self, title)
        if color.isValid():
            self.set(key, color.name())

    def choose_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Background picture", "", "Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.webp)")
        if path:
            self.set("background_image", path)

    def fields(self, form, key, fields):
        """A checkbox for each of `fields`, ticked when its id is in the setting `key`."""
        for field, text in fields:
            box = QCheckBox(text)
            box.setChecked(field in self.window.settings[key])
            box.toggled.connect(lambda on, field=field: self.set_field(key, field, on))
            form.addRow(box)

    def set_field(self, key, field, on):
        fields = [name for name in self.window.settings[key] if name != field]
        self.set(key, fields + [field] if on else fields)


class ControlsDialog(QDialog):
    """Every action with its current and default keys. Select one to change its
    keys; a key taken from another action is moved, never shared."""

    def __init__(self, window, actions):
        super().__init__(window)
        self.window = window
        self.actions = actions  # [(id, label, default keys)]
        self.setWindowTitle("Controls")
        self.resize(640, 560)

        self.table = QTableWidget(len(actions), 3)
        self.table.setHorizontalHeaderLabels(["Action", "Keys", "Default"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.currentCellChanged.connect(lambda *_: self.show_editor())

        self.editor = QGroupBox()
        self.editor_layout = QVBoxLayout(self.editor)
        self.message = QLabel()
        self.message.setWordWrap(True)

        reset_all = QPushButton("Reset all to defaults")
        reset_all.clicked.connect(self.reset_all)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        bottom = QHBoxLayout()
        bottom.addWidget(reset_all)
        bottom.addStretch()
        bottom.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addWidget(self.editor)
        layout.addWidget(self.message)
        layout.addLayout(bottom)
        self.fill_table()
        self.table.selectRow(0)

    def keys(self, name):
        defaults = next(keys for id_, _, keys in self.actions if id_ == name)
        return [portable(key) for key in self.window.settings["keys"].get(name, defaults)]

    def fill_table(self):
        for row, (name, label, defaults) in enumerate(self.actions):
            for column, text in enumerate((label, native(self.keys(name)), native(defaults))):
                self.table.setItem(row, column, QTableWidgetItem(text))

    def current(self):
        return self.actions[max(0, self.table.currentRow())]

    def show_editor(self):
        while self.editor_layout.count():
            item = self.editor_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        name, label, _ = self.current()
        self.editor.setTitle(f"Keys for “{label}”")
        self.edits = []
        for key in self.keys(name) + [""]:  # the empty one adds a key
            edit = QKeySequenceEdit(QKeySequence(key))
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            edit.setToolTip("Click, then press the new key" if not key else "Click to change; ✕ removes it")
            edit.editingFinished.connect(self.edited)
            edit.keySequenceChanged.connect(lambda seq, e=edit: seq.isEmpty() and e.editingFinished.emit())
            self.editor_layout.addWidget(edit)
            self.edits.append(edit)
        reset = QPushButton("Reset to default")
        reset.clicked.connect(lambda: self.set_keys(name, None))
        self.editor_layout.addWidget(reset)

    def edited(self):
        name = self.current()[0]
        self.set_keys(name, [edit.keySequence().toString(PORTABLE) for edit in self.edits])

    def set_keys(self, name, keys):
        """Give `name` these keys (None: its defaults), taking them from other actions."""
        settings = self.window.settings["keys"]
        settings.pop(name, None)
        if keys is not None:
            settings[name] = list(dict.fromkeys(key for key in keys if key))
        mine = set(self.keys(name))
        moved = []
        for other, label, _ in self.actions:
            theirs = self.keys(other)
            if other != name and mine & set(theirs):
                moved += [f"{native([key])} from “{label}”" for key in theirs if key in mine]
                settings[other] = [key for key in theirs if key not in mine]
        for other, _, defaults in self.actions:  # an override equal to the defaults is no override
            if settings.get(other) == [portable(key) for key in defaults]:
                del settings[other]
        self.message.setText("Moved " + ", ".join(moved) + "." if moved else "")
        self.window.settings_changed("keys")
        self.fill_table()
        QTimer.singleShot(0, self.show_editor)  # not now: the edit that called us is in use

    def reset_all(self):
        self.window.settings["keys"].clear()
        self.message.setText("")
        self.window.settings_changed("keys")
        self.fill_table()
        QTimer.singleShot(0, self.show_editor)
