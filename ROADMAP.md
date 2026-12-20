# Roadmap

Features are built in this order. Each phase builds on the ones before it, and
each ships with its own tests and a passing Windows build.

Status: all eight phases are built.

1. **Foundation**
   - Settings and per-document state saved to the user's config folder. Documents
     are recognised by their content, so state follows a file that is moved or
     renamed; a file changed by another app keeps its state by its path. Each
     save writes only what changed, so two windows keep each other's changes.
   - Reopening a document returns to the page where you left off, at the same zoom.
   - Every key binding becomes a named action with default keys and user
     overrides. The top bar, the bottom bar and the keybind editor all use these
     actions.

2. **Top bar and settings**
   - A flat top bar: Open, Contents, Notes, Controls, Options, and toggles for dark
     mode and the reading timer. Every entry also has a keybind.
   - Options: a settings dialog whose changes apply immediately.
   - Controls: every action with its default keys and its current keys. Actions
     can have several keys. A key taken from another action is moved, never
     duplicated. Each action, or everything at once, can be reset.
   - One key hides or shows both bars, for distraction-free reading.

3. **Table of contents**
   - Uses the document's own outline (PDF bookmarks, EPUB navigation). PDFs
     without one get chapters from their printed contents page, else detected
     from heading font sizes, on a best-effort basis.
   - A side panel opened by keybind or from the top bar. Subchapters are indented
     one step per level, and each entry shows its page.
   - A star next to each chapter marks it as a favourite. Favourites are saved
     per document and also listed in a Favourites group at the top.
   - Back navigation (Alt+Left or Backspace) returns to where you were before any
     jump.

4. **Bottom bar and reading timer**
   - Fields that can be turned on or off in Options: Pages, Current page, Pages
     left, Chapter, Pages in chapter, Current page in chapter, Pages to next
     chapter. By default it shows the current page out of the total, the chapter,
     and the pages to the next chapter.
   - A per-document reading timer, saved between sessions, with a pause button and
     a keybind. It also pauses by itself while the window is minimized or after 5
     minutes without input, and resumes on the next input. It can be hidden in
     Options.

5. **Dark mode and background**
   - Dark mode inverts page colours (setting and keybind). Smart dark mode leaves
     pictures alone. A page that is one big picture, such as a scan, is still
     inverted, so scanned books also go dark.
   - The colour around the pages can be changed.
   - A custom background image, pinned to the window's top-left corner at its own
     size: resizing the window only reveals or hides parts of it. Sliders set its
     blur and opacity.

6. **Highlights and notes**
   - Drag across text to select it, word by word, across pages. Ctrl+C copies it.
   - A keybind highlights the selection in the highlight colour set in Options.
   - A Notes panel lists every highlight. Each entry has an editable title, the
     highlighted text, a smaller notes box and its page, which you click to jump
     there. Entries can be deleted.
   - Optionally, hovering a highlight shows its notes.
   - Each entry has a "show in contents" checkbox, and the contents panel has a
     toggle to show or hide highlights. Shown highlights appear under their
     chapter, by title and page.

7. **Smart footnotes**
   - Footnote and endnote markers are found from the document's own links (most
     EPUBs and many PDFs). Raised numbers and symbols (¹, *, †, ⁱ) are also
     detected where there are no links, and numbers glued to a word's
     punctuation ("truths.1"), as scans and some fonts set them.
   - The text a marker belongs to lights up like a button when hovered:
     - Marker mid-paragraph, right after a full stop: the sentence.
     - Marker mid-paragraph, not after a full stop: the word.
     - Marker at the end of a paragraph, after a full stop: the paragraph.
     - Anything else: the paragraph.
   - Clicking jumps to the note, which flashes briefly. Clicking the note's own
     marker jumps back; so does Alt+Left.
   - An option also shows the note in a popup on hover.
   - Other links inside the document light up and jump the same way.
   - A Footnotes panel lists every footnote like the notes: number, page, the
     words it is about and the note. It stacks under the contents or the notes,
     and a button swaps between them.

8. **Discord Rich Presence**
   - Off by default. When on, Discord shows the document title, page, chapter
     and time read; each can be turned off in Options.
   - The picture is the top of the first page. Discord only shows pictures from
     the web, so it is uploaded to Litterbox, which deletes it after 3 days.

Not planned unless asked: full-text search, printing, editing the file itself
(highlights are stored by the app, not written into the PDF).
