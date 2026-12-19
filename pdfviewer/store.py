"""Settings and per-document state, saved as JSON in the user's config folder."""

import copy
import hashlib
import json
import os

from PySide6.QtCore import QStandardPaths

DEFAULTS = {
    "keys": {},  # action id -> list of key sequences, only for actions the user changed
    "show_bars": True,
    "status_fields": ["current_page", "pages", "chapter", "to_next_chapter"],
    "show_timer": True,
    "dark_mode": False,
    "smart_dark": True,  # leave pictures as they are in dark mode
    "background": "#3c3c3c",
    "background_image": "",
    "background_blur": 0,  # px
    "background_opacity": 100,  # percent
    "highlight_color": "#ffd54f",
    "notes_on_hover": True,
    "highlights_in_contents": True,
    "footnote_preview": False,  # show a footnote's text when hovering what it is about
    "footnotes_under": "contents",  # or "notes": where the footnotes panel sits
    "discord": False,  # Rich Presence: off until the user turns it on
    "discord_fields": ["title", "current_page", "pages", "chapter", "time"],
    "discord_cover": True,  # uploads the top of the first page to Litterbox for 3 days
}


def folder():
    # PDFVIEWER_HOME keeps the data elsewhere, for tests or a portable copy.
    return os.environ.get("PDFVIEWER_HOME") or QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.AppConfigLocation
    )


def _read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=1)
    os.replace(temporary, path)  # all or nothing: a crash never leaves half a file


class Settings(dict):
    def __init__(self):
        super().__init__(copy.deepcopy(DEFAULTS))
        self._path = os.path.join(folder(), "settings.json")
        self.update(_read(self._path))

    def save(self):
        _write(self._path, self)


def document_key(path):
    """Identify a file by its content, so its state follows it when moved or renamed."""
    chunk = 1 << 20
    size = os.path.getsize(path)
    digest = hashlib.sha1(str(size).encode())
    with open(path, "rb") as file:
        digest.update(file.read(chunk))
        file.seek(max(0, size - chunk))
        digest.update(file.read(chunk))
    return digest.hexdigest()


class DocumentState(dict):
    """What the app remembers about one document: position, zoom, and later
    the timer, favourites and highlights."""

    def __init__(self, path):
        self._path = os.path.join(folder(), "documents", document_key(path) + ".json")
        super().__init__(_read(self._path))

    def save(self):
        _write(self._path, self)
