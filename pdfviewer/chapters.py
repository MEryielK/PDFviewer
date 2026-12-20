"""Chapters: the document's own outline, or headings found in the text: those
its printed contents page lists, else those set in larger type.

An entry is (level, title, page index, y in points), level 1 being the top.
"""

import bisect
import re
import time
import unicodedata
from collections import Counter

HEADING_SIZE = 1.2  # times the body font size, at least
MAX_LEVELS = 3
CONTENTS_TITLES = {"contents", "table of contents"}
PAGE_NUMBER = re.compile(r"\d{1,4}|[ivxlcdm]{1,7}", re.IGNORECASE)
WITH_PAGE_NUMBER = re.compile(r"(.*?\w.*?)[\s.·…_]+(\d{1,4}|[ivxlcdm]{1,7})", re.IGNORECASE)  # "Habit .... 19"
NUMBERING = re.compile(r"^\s*(chapter\s+)?(\d{1,3}|[ivxlc]{1,6})[.:)]\s+", re.IGNORECASE)  # "1. " before a title
NUMERALS = "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX".split()


def plain(text):
    """Text reduced for comparing titles: lower case, words only."""
    text = unicodedata.normalize("NFKD", text).lower()
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def contents_page(pages):
    """Lines of the printed table of contents after its heading, and the last
    page it is on; ([], None) if there is none near the start. `pages`: the
    lines of each page, as Document.lines gives them. Of several (a summary,
    then the full contents) the one with most entries."""
    best = [], None
    for start in range(min(len(pages), max(20, len(pages) // 5))):
        texts = [text for text, _, _ in pages[start]]
        heading = next((i for i, text in enumerate(texts) if plain(text) in CONTENTS_TITLES), None)
        if heading is None:
            continue
        lines, last, blank = texts[heading + 1 :], start, 0
        for page in range(start + 1, min(len(pages), start + 10)):
            texts = [text for text, _, _ in pages[page]]
            if not texts:
                blank += 1
                if blank > 2:
                    break
                continue
            numbered = sum(bool(PAGE_NUMBER.fullmatch(t) or WITH_PAGE_NUMBER.fullmatch(t)) for t in texts)
            if numbered * 3 < len(texts):  # the contents have ended
                break
            lines += texts
            last, blank = page, 0
        if len(contents_titles(lines)) > len(contents_titles(best[0])):
            best = lines, last
    return best


def contents_titles(lines):
    """Each entry of a contents page as its last few lines, the title being some
    of the last ones: earlier ones may be a running header such as "Page viii"."""
    # Page numbers on lines of their own, or at the end of each title's line.
    separate = sum(bool(PAGE_NUMBER.fullmatch(text)) for text in lines) >= 3
    entries, pending = [], []
    for text in lines:
        if PAGE_NUMBER.fullmatch(text):
            if separate and pending:
                entries.append(pending[-3:])
            pending = []
            continue
        numbered = None if separate else WITH_PAGE_NUMBER.fullmatch(text)
        if numbered:
            entries.append((pending + [numbered.group(1)])[-3:])
            pending = []
        else:
            pending.append(text)
    return entries


def from_contents(pages, body):
    """Entries for the headings a printed contents page lists, found in order in
    the text after it; [] if there is no contents page."""
    lines, last = contents_page(pages)
    titles = contents_titles(lines)
    if not titles:
        return []
    lines = [(page, text, size, y) for page in range(last + 1, len(pages)) for text, size, y in pages[page]]
    words = [plain(text) for _, text, _, _ in lines]
    starts = {}  # first word of a line -> indexes of the lines it starts
    for index, line in enumerate(words):
        starts.setdefault(line.split(" ")[0], []).append(index)

    def find(title, start):
        """(index of the first line, title as found) at or after `start`, or None."""
        keys = {plain(title), plain(NUMBERING.sub("", title))} - {""}
        for first in sorted({k.split(" ")[0] for k in keys}):
            for i in starts.get(first, [])[bisect.bisect_left(starts.get(first, []), start) :]:
                joined, near = "", None
                for j in range(i, min(i + 3, len(lines))):
                    if lines[j][0] != lines[i][0]:
                        break
                    joined = (joined + " " + words[j]).strip()
                    if joined in keys and not lines[j][1].endswith((".", ",", ";")):  # not the end of a sentence
                        return i
                    if not any(key.startswith(joined + " ") for key in keys):
                        break
                    if lines[j][2] >= body * HEADING_SIZE:
                        near = i  # a large heading that starts the title, like "Foreword" for "Foreword by ..."
                if near is not None:
                    return near
        return None

    found, start = [], 0
    for candidates in titles:
        for count in range(len(candidates), 0, -1):  # longest first
            title = " ".join(candidates[-count:])
            index = find(title, start)
            if index is not None:
                page, _, size, y = lines[index]
                found.append((title, page, size, y))
                start = index + 1
                break
    sizes = sorted({size for _, _, size, _ in found}, reverse=True)
    return [(min(sizes.index(size) + 1, MAX_LEVELS), title, page, y) for title, page, size, y in found]


class HeadingDetector:
    """Finds headings in a document without an outline, a few pages at a time,
    so the window stays responsive on long documents."""

    def __init__(self, document):
        self.document = document
        self.page = 0
        self.lines = []  # (page, text, size, y) of lines short enough to be headings
        self.pages = []  # each page's lines, for reading a contents page
        self.sizes = Counter()  # characters set in each font size
        self.source = None  # after result(): "contents page" or "heading sizes"

    @property
    def progress(self):
        return self.page / len(self.document.page_sizes)

    def step(self, seconds=0.03):
        """Read pages for about `seconds`. True once every page has been read."""
        end = time.monotonic() + seconds
        while self.page < len(self.document.page_sizes) and time.monotonic() < end:
            lines = [(text, round(size * 2) / 2, y) for text, size, y in self.document.lines(self.page)]
            for text, size, y in lines:
                self.sizes[size] += len(text)
                if len(text) <= 90 and any(char.isalpha() for char in text):
                    self.lines.append((self.page, text, size, y))
            self.pages.append([line for line in lines if len(line[0]) <= 90])
            self.page += 1
        return self.page == len(self.document.page_sizes)

    def result(self):
        if not self.sizes:
            return []
        body = self.sizes.most_common(1)[0][0]
        found = from_contents(self.pages, body)
        if len(found) >= 3:
            self.source = "contents page"
            return found
        self.source = "heading sizes"
        # Sections numbered I, II, III on lines of their own, at the text's size.
        numbered, count = set(), 0
        for index, (_, text, size, _) in enumerate(self.lines):
            if text in NUMERALS and size >= body * 0.95 and NUMERALS.index(text) in (0, count):
                numbered.add(index)
                count = NUMERALS.index(text) + 1
        if len(numbered) < 2:
            numbered = set()
        heads = [line for index, line in enumerate(self.lines) if line[2] >= body * HEADING_SIZE or index in numbered]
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
