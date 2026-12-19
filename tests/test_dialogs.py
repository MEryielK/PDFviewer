"""The Controls and Options dialogs."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest

from conftest import app, press
from pdfviewer.app import ACTIONS, DISCORD_FIELDS, STATUS_FIELDS
from pdfviewer.dialogs import ControlsDialog, OptionsDialog


def shortcuts(window, name):
    return [key.toString() for key in window.actions[name].shortcuts()]


def test_a_key_taken_from_another_action_moves(window):
    dialog = ControlsDialog(window, ACTIONS)
    dialog.set_keys("zoom_in", ["J"])
    assert shortcuts(window, "zoom_in") == ["J"]
    assert shortcuts(window, "scroll_down") == ["Down"]
    assert "Scroll down" in dialog.message.text()

    dialog.set_keys("zoom_in", None)  # back to defaults; J stays gone from scroll_down
    assert shortcuts(window, "zoom_in") == ["+", "Ctrl++", "Ctrl+="]
    dialog.reset_all()
    assert shortcuts(window, "scroll_down") == ["J", "Down"]
    assert window.settings["keys"] == {}


def test_pressing_a_key_in_the_editor_adds_it(window):
    dialog = ControlsDialog(window, ACTIONS)
    dialog.show()
    dialog.table.selectRow([name for name, *_ in ACTIONS].index("fullscreen"))
    app.processEvents()
    empty = dialog.edits[-1]
    empty.setFocus()
    QTest.keyClick(empty, Qt.Key.Key_X, Qt.KeyboardModifier.ControlModifier)
    app.processEvents()
    assert shortcuts(window, "fullscreen") == ["F11", "Ctrl+X"]
    dialog.close()


def test_bars_toggle_and_are_remembered(window):
    assert window.top_bar.isVisible()
    press(window.view, Qt.Key.Key_B)
    assert not window.top_bar.isVisible()
    assert window.settings["show_bars"] is False
    OptionsDialog(window, STATUS_FIELDS, DISCORD_FIELDS).set("show_bars", True)
    assert window.top_bar.isVisible()


def test_top_bar_buttons_never_take_the_keyboard(window, files):
    window.open_file(str(files / "mixed.pdf"))
    button = window.top_bar.widgetForAction(window.actions["controls"])
    assert button.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert app.focusWidget() in (window.view, window.view.viewport())
    press(window.view, Qt.Key.Key_Space)
    assert window.view.verticalScrollBar().value() > 0
