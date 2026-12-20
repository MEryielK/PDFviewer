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

## Windows app

GitHub builds `PDFviewer.exe` whenever the code changes: open the repository's
**Actions** tab, pick the latest **Windows exe** run, and download
**PDFviewer-windows** under *Artifacts* (a zip with the exe inside; kept for 90
days).

For a permanent download link, publish a release: on GitHub open **Releases** →
**Draft a new release**, type a new tag such as `v0.1.0`, and publish. The exe
is attached to it a few minutes later. Pushing a tag does the same:

```bash
git tag v0.1.0
```
```bash
git push origin v0.1.0
```

The exe is a single file with nothing to install; it unpacks itself on each
start, which takes a second or two. To open PDFs with it from Explorer,
right-click one, choose *Open with* → *Choose another app*, and pick the exe.

The exe is not code-signed, so the first time Windows says it protected your
PC: choose *More info*, then *Run anyway*.

To build it yourself on Windows:

```bash
pip install . pyinstaller
```
```bash
pyinstaller pdfviewer.spec
```

The exe lands in `dist\PDFviewer.exe`.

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
| `t`                        | Show or hide the contents      |
| `n`                        | Show or hide the notes         |
| `f`                        | Show or hide the footnotes     |
| `Ctrl+H`                   | Highlight the selected text    |
| `Ctrl+C`                   | Copy the selected text         |
| `Alt+←`, `Backspace`       | Back to where you were         |
| `b`                        | Show or hide the bars          |
| `p`                        | Pause or resume reading timer  |
| `i`                        | Dark mode                      |
| `F11`                      | Full screen                    |
| `Ctrl+K`                   | Controls: change any key       |
| `Ctrl+,`                   | Options                        |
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

- Each document reopens where you left off, at the same zoom. Settings and
  this per-document state are kept in your user config folder. A document
  keeps its highlights and notes when moved or renamed, and when another app
  saves changes to it (same place, same number of pages).
- The contents panel uses the document's own table of contents. Without one
  (bookmarks that only mark pages, as calibre makes, don't count), chapters
  are read from the book's printed contents page (the fullest one, when a
  short summary comes first) and found in the text, or else guessed from
  heading sizes and from sections numbered I, II, III on lines of their own.
  Click a star to add a chapter to the Favourites at the top.
- The bottom bar shows the page, chapter and a reading timer per document.
  Choose its fields in Options. The timer stops while the window is minimized
  or after 5 minutes without input, and `p` pauses it.
- Dark mode inverts the pages but leaves pictures in their own colours (turn
  that off in Options to invert everything). Scanned pages are inverted too.
- Options, Appearance sets the colour around the pages, or a picture there
  with blur and opacity. The picture is pinned to the window's top-left
  corner: resizing shows more or less of it.
- Drag over text to select it. `Ctrl+H` highlights it; the Notes panel lists
  every highlight with a title, the text and your notes. Click a highlight to
  open its notes. Mark one “In contents” to list it in the contents under its
  chapter. Highlight colour and showing notes on hover are in Options.
- Footnotes: hover the words a footnote marker belongs to and they light up;
  click to jump to the note, and click the note's own number to jump back.
  Options can also show the note when hovering. Markers come from the
  document's links, from small raised numbers and symbols, from italic one-
  or two-digit numbers, or from smaller ones stuck to a word ("pleasure.11").
  Asterisks count at any size ("sat*", "warm.**"), but not "*emphasis*" or
  "* * *"; so do numbers at the text's own size right after a word's
  punctuation ("truths.1"), but not "p.3". Powers and fractions ("x²", "½")
  are not markers. A note's number at the start of any line of small print
  begins a note, even in a paragraph shared with other notes or text.
  The Footnotes panel (`f`) lists every footnote with its page, the words it
  is about and its note. It sits under the contents or under the notes; the
  ⇄ button swaps.
- Discord: Options, Discord shows what you are reading on your Discord
  profile (off by default; needs the Discord app running). Choose which
  details it shows. The cover picture is the top of the first page, uploaded
  to litterbox.catbox.moe because Discord only shows pictures from the web;
  anyone with its address can see it for 3 days. Untick it to upload nothing.
- EPUB books are laid out into A5-sized pages at an 11 pt font size
  (`pdfviewer/document.py`).
- Password-protected PDFs ask for the password when opened.
- PyMuPDF is licensed under the AGPL. That is fine for personal use; if you
  ever distribute this app, it has to be under an AGPL-compatible licence too.
