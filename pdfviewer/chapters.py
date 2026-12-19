"""Chapters: the document's own outline, or headings found from font sizes.

An entry is (level, title, page index, y in points), level 1 being the top.
"""

import time
from collections import Counter

HEADING_SIZE = 1.2  # times the body font size, at least
MAX_LEVELS = 3


class HeadingDetector:
    """Finds headings in a document without an outline, a few pages at a time,
    so the window stays responsive on long documents."""

    def __init__(self, document):
        self.document = document
        self.page = 0
        self.lines = []  # (page, text, size, y) of lines short enough to be headings
        self.sizes = Counter()  # characters set in each font size

    @property
    def progress(self):
        return self.page / len(self.document.page_sizes)

    def step(self, seconds=0.03):
        """Read pages for about `seconds`. True once every page has been read."""
        end = time.monotonic() + seconds
        while self.page < len(self.document.page_sizes) and time.monotonic() < end:
            for text, size, y in self.document.lines(self.page):
                size = round(size * 2) / 2
                self.sizes[size] += len(text)
                if len(text) <= 90 and any(char.isalpha() for char in text):
                    self.lines.append((self.page, text, size, y))
            self.page += 1
        return self.page == len(self.document.page_sizes)

    def result(self):
        if not self.sizes:
            return []
        body = self.sizes.most_common(1)[0][0]
        heads = [line for line in self.lines if line[2] >= body * HEADING_SIZE]
        # The same text on several pages is a running header, not a chapter.
        pages = Counter(text for _, text in {(page, text) for page, text, _, _ in heads})
        heads = [line for line in heads if pages[line[1]] <= 2]
        # A title broken over several lines becomes one entry.
        merged = []  # [page, text, size, first y, last y]
        for page, text, size, y in heads:
            last = merged[-1] if merged else None
            if last and last[0] == page and last[2] == size and 0 <= y - last[4] < size * 1.6:
                last[1] += " " + text
                last[4] = y
            else:
                merged.append([page, text, size, y, y])
        levels = sorted({size for _, _, size, _, _ in merged}, reverse=True)
        return [
            (min(levels.index(size) + 1, MAX_LEVELS), text, page, y)
            for page, text, size, y, _ in merged
        ]


# shortcut: English words only; add other languages' words if users read those books.
PART_WORDS = ("part ", "book ", "volume ")


def chapter_level(entries):
    """The level that holds the chapters: the top one with more than one entry
    (a lone top entry is usually the book's own title), going one deeper past
    "Part One"-style levels."""
    counts = Counter(level for level, *_ in entries)
    levels = sorted(counts)
    for index, level in enumerate(levels):
        titles = [title.lower() for depth, title, *_ in entries if depth == level]
        parts = sum(title.startswith(PART_WORDS) for title in titles)
        if counts[level] > 1 and not (parts * 2 > len(titles) and index + 1 < len(levels)):
            return level
    return levels[-1] if levels else 1


def chapter_at(entries, page, pages):
    """(title, first page, page after its last) of the chapter holding `page`,
    or None before the first chapter. Parts above chapter level also end one."""
    level = chapter_level(entries)
    # Stable sort by page keeps outline order, so a chapter wins over its part on a shared page.
    starts = sorted(((start, title) for depth, title, start, _ in entries if depth <= level), key=lambda s: s[0])
    current = [(start, title) for start, title in starts if start <= page]
    if not current:
        return None
    start, title = current[-1]
    end = next((later for later, _ in starts if later > start), pages)
    return title, start, end
