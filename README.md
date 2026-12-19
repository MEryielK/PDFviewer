# PDFviewer

A minimal, keyboard-driven document viewer in the spirit of
[sioyek](https://sioyek.info). It opens **PDF** and **EPUB** files and shows
nothing but the pages: no menus, toolbars, status bar or scrollbars.

Rendering is done by [MuPDF](https://mupdf.com) (through PyMuPDF), the same
engine sioyek uses; the window is [Qt](https://www.qt.io) (through PySide6).

## Run

Needs Python 3.9 or newer.

```bash
pip install .
```
```bash
pdfviewer path/to/file.pdf
```

`python -m pdfviewer path/to/file.pdf` works too. You can also start it
without a file and open one with `Ctrl+O`, or drop a file onto the window.

## Keys

| Keys                       | Action                         |
| -------------------------- | ------------------------------ |
| `Ctrl+O`, `o`              | Open a file                    |
| `j` / `k`, `↓` / `↑`       | Scroll down / up               |
| `h` / `l`, `←` / `→`       | Scroll left / right            |
| `Space`, `PgDn`            | Next screen                    |
| `Shift+Space`, `PgUp`      | Previous screen                |
| `g`, `Home`                | Start of document              |
| `G`, `End`                 | End of document                |
| `+`, `Ctrl+=`, `Ctrl+wheel`| Zoom in                        |
| `-`, `Ctrl+-`, `Ctrl+wheel`| Zoom out                       |
| `=`, `Ctrl+0`              | Fit page to window width       |
| `F11`                      | Full screen                    |
| `Ctrl+W`, `Ctrl+Q`         | Quit                           |

The mouse wheel scrolls; `Shift+wheel` scrolls sideways. On macOS, `Ctrl` in
these keys is the `⌘` key.

## Tests

```bash
pip install pytest
```
```bash
python -m pytest
```

## Notes

- EPUB books are laid out into A5-sized pages at an 11 pt font size
  (`pdfviewer/document.py`).
- Password-protected PDFs ask for the password when opened.
- PyMuPDF is licensed under the AGPL. That is fine for personal use; if you
  ever distribute this app, it has to be under an AGPL-compatible licence too.
