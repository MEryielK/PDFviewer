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
    temporary = f"{path}.{os.getpid()}.tmp"  # one per process: two windows may save at once
    with open(temporary, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=1)
    os.replace(temporary, path)  # all or nothing: a crash never leaves half a file


def _save(path, data, keys):
    """Write `keys` of `data` over the file as it is now, so what another
    window saved under other keys since we read it is kept."""
    stored = _read(path)
    for key in keys:
        if key in data:
            stored[key] = data[key]
        else:
            stored.pop(key, None)
    _write(path, stored)


class Settings(dict):
    def __init__(self):
        super().__init__(copy.deepcopy(DEFAULTS))
        self._path = os.path.join(folder(), "settings.json")
        self.update(_read(self._path))

    def save(self, key, *more):
        """Save the settings named; only those, see _save."""
        _save(self._path, self, (key, *more))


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
    """What the app remembers about one document: position, zoom, reading
    time, chapters found, favourites and highlights."""

    def __init__(self, path, pages):
        documents = os.path.join(folder(), "documents")
        key = document_key(path)
        self._path = os.path.join(documents, key + ".json")
        super().__init__(_read(self._path))
        # The key changes with the file's bytes, as when another app saves the
        # file. Each path's last key, with its page count, finds the notes again.
        index_path = os.path.join(documents, "paths.json")
        where = os.path.normcase(os.path.abspath(path))
        old_key, old_pages = _read(index_path).get(where, (None, None))
        if old_key != key:
            if not self and old_pages == pages:  # same page count: the same document, changed
                self.update(_read(os.path.join(documents, old_key + ".json")))
                if self:
                    _write(self._path, self)
            _write(index_path, {**_read(index_path), where: [key, pages]})

    def save(self, key, *more):
        """Save the entries named; only those, see _save."""
        _save(self._path, self, (key, *more))
