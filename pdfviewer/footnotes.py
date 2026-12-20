"""Footnotes: the markers in the text (small raised numbers or symbols), what
each one is about (a word, a sentence or the whole paragraph), and its note.

Boxes are (x0, y0, x1, y1) in points on the page as shown, turned pages included.
"""

import re
from collections import Counter

import pymupdf

MARK = re.compile(r"\d{1,3}|[*†‡§¶]{1,3}")
TRAILING_MARK = re.compile(rf"(?:{MARK.pattern})$")
SHORT_NUMBER = re.compile(r"\d{1,2}")  # italic, or smaller and stuck to a word: a marker even on the line
# "2. ", "3 " or "11Ibid." starting a note in small print; not "1990", "3rd" or "1.5".
PLAIN_NOTE = re.compile(r"(\d{1,3}|[*†‡§¶]{1,3})(?:[.)](?!\d)|(?![\d.,]|st|nd|rd|th))")
SENTENCE_END = (".", "!", "?")
CLOSING = "\"'”’)]»"
SMALL = 0.85  # a marker is at most this size of its line's text
RISE = 0.15  # and sits at least this much of that size above the line
SMALLER = 0.9  # a marker on the line, stuck to a word, is at most this size of the line's text


def is_raised(span, line):
    if span["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT:
        return True
    main = max(line["spans"], key=lambda s: s["size"])
    rise = main["origin"][1] - span["origin"][1]
    return span["size"] <= SMALL * main["size"] and rise >= RISE * main["size"]


def is_stuck_small(line, index):
    """Whether span `index` of a line is a smaller number stuck to the word
    before it ("pleasure.11"), not lowered like a subscript."""
    span, spans = line["spans"][index], line["spans"]
    if index == 0 or not SHORT_NUMBER.fullmatch(span["text"]) or spans[index - 1]["text"][-1:].isspace():
        return False
    main = max(spans, key=lambda s: s["size"])
    return span["size"] <= SMALLER * main["size"] and span["origin"][1] <= main["origin"][1] + 0.05 * main["size"]


def ends_sentence(text):
    return text.rstrip(CLOSING).endswith(SENTENCE_END)


def line_boxes(words):
    """One box per line around `words` (tuples from get_text("words"))."""
    boxes = {}
    for x0, y0, x1, y1, _, block, line, *_ in words:
        box = boxes.get((block, line))
        boxes[(block, line)] = (x0, y0, x1, y1) if box is None else (
            min(box[0], x0), min(box[1], y0), max(box[2], x1), max(box[3], y1)
        )
    return list(boxes.values())


def area(boxes):
    return sum((x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in boxes)


def analyse(page, body=None):
    """{"refs", "notes", "links"} of a pymupdf page.

    refs: a marker in the text: {"mark", "box", "region" (boxes of what it is
    about), "target" ((page, y) from a link on it, or None)}, smallest region first.
    body: the document's body text size; by default this page's most common size,
    which pages full of quotations or notes get wrong.
    notes: a note's own marker: {"mark", "box", "y", "area" (its block), "text"}.
    links: other links inside the document: {"box", "target"}.
    """
    words = page.get_text("words")
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    sizes, spans, marks = Counter(), [], []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            for index, span in enumerate(line["spans"]):
                text = span["text"].strip()
                sizes[round(span["size"], 1)] += len(text)
                spans.append((pymupdf.Rect(span["bbox"]), span["size"]))
                raised = MARK.fullmatch(text) and is_raised(span, line)
                italic = span["flags"] & pymupdf.TEXT_FONT_ITALIC and SHORT_NUMBER.fullmatch(text)
                if raised or italic or is_stuck_small(line, index):
                    marks.append((pymupdf.Rect(span["bbox"]), text, bool(raised)))
    body = body or (sizes.most_common(1)[0][0] if sizes else 0)

    # An asterisk is often set at the text's own size, inside its word's span
    # ("sat*"), so the words are searched too. Not "*word*" (emphasis), nor a
    # lone "*" starting a line (a bullet).
    for index, (x0, y0, x1, y1, text, block, line, _) in enumerate(words):
        stars = len(text) - len(text.rstrip("*"))
        if not 1 <= stars <= 3 or text.startswith("*") and stars < len(text):
            continue
        if stars == len(text) and (index == 0 or words[index - 1][5:7] != (block, line)):
            continue
        box = pymupdf.Rect(x1 - (x1 - x0) * stars / len(text), y0, x1, y1)
        if not any(box.intersects(rect) for rect, _, _ in marks):  # not already found raised
            marks.append((box, "*" * stars, False))

    def word_at(point):
        for index, word in enumerate(words):
            if word[0] <= point.x <= word[2] and word[1] <= point.y <= word[3]:
                return index
        return None

    def size_at(point):
        return next((size for rect, size in spans if point in rect), body)

    blocks = {}  # block number -> indexes of its words
    for index, word in enumerate(words):
        blocks.setdefault(word[5], []).append(index)

    refs, notes, note_blocks = [], [], set()

    def add_note(mark, box, indexes, prefix):
        """A note made of the words at `indexes`; `prefix`: how much of the
        first word is the marker."""
        first = words[indexes[0]][4][prefix:]
        text = " ".join(([first] if first else []) + [words[i][4] for i in indexes[1:]]).strip()
        if text:
            notes.append({"mark": mark, "box": box, "words": indexes, "text": text})
            note_blocks.add(words[indexes[0]][5])

    for rect, mark, raised in marks:
        index = word_at(rect.tl + (rect.br - rect.tl) * 0.5)
        if index is None:
            continue
        word, block = words[index][4], words[index][5]
        in_block = blocks[block]
        if index == in_block[0] and word.startswith(mark):
            if raised:  # starts its block: a note. An italic number there is more likely a page number.
                add_note(mark, tuple(rect), in_block, len(mark))
            continue
        if word == mark and index > in_block[0]:  # "dog. 1": about the word before
            index -= 1
            before = words[index][4]
        else:
            before = word[: -len(mark)] if word.endswith(mark) and word != mark else word
        position = in_block.index(index)
        last = all(MARK.fullmatch(words[i][4]) for i in in_block[position + 1 :])  # only marks follow
        if ends_sentence(before) and not last:  # the sentence that ends here
            start = position
            while start > 0 and not ends_sentence(TRAILING_MARK.sub("", words[in_block[start - 1]][4])):
                start -= 1
            about = in_block[start : position + 1]
        elif not ends_sentence(before) and not last:  # one word mid-paragraph
            about = [index]
        else:  # the end of the paragraph, or unsure
            about = in_block
        refs.append({"mark": mark, "box": tuple(rect), "region": line_boxes([words[i] for i in about]), "target": None})

    # Notes in small print that start with a plain "2." rather than a raised
    # mark: at the start of any line, as one block can hold several notes.
    for block, indexes in blocks.items():
        if block in note_blocks:
            continue
        starts = []  # (word index, match)
        for position, i in enumerate(indexes):
            word = words[i]
            plain = PLAIN_NOTE.match(word[4])
            if not plain or (position and word[6] == words[indexes[position - 1]][6]):
                continue  # not a number starting a line
            if size_at(pymupdf.Point((word[0] + word[2]) / 2, (word[1] + word[3]) / 2)) >= 0.95 * body:
                continue
            mark = plain.group(1)
            if starts and mark.isdigit() and starts[-1][1].group(1).isdigit():
                if int(mark) != int(starts[-1][1].group(1)) + 1:
                    continue  # numbers count up within a block: "12 vols." on a wrapped line is no note
            starts.append((i, plain))
        for number, (i, plain) in enumerate(starts):
            end = indexes.index(starts[number + 1][0]) if number + 1 < len(starts) else len(indexes)
            first = words[i]
            # The marker's share of the word's width: "11" of "11Ibid.,".
            x1 = first[0] + (first[2] - first[0]) * plain.end() / len(first[4])
            add_note(plain.group(1), (first[0], first[1], x1, first[3]), indexes[indexes.index(i) : end], plain.end())

    turn = page.rotation_matrix

    def shown(box):
        return tuple(pymupdf.Rect(box) * turn)

    for note in notes:
        block_box = line_boxes([words[i] for i in note.pop("words")])
        note["box"] = shown(note["box"])
        note["area"] = [shown(box) for box in block_box]
        note["y"] = min(box[1] for box in note["area"])
    for ref in refs:
        ref["box"] = shown(ref["box"])
        ref["region"] = [shown(box) for box in ref["region"]]
    refs.sort(key=lambda ref: area(ref["region"]))

    links = []
    for link in page.get_links():  # link boxes come already turned
        if link["kind"] != pymupdf.LINK_GOTO or link.get("page", -1) < 0:
            continue
        box = pymupdf.Rect(link["from"])
        target = (link["page"], max(0.0, link["to"].y) if link.get("to") else 0.0)
        on = [ref for ref in refs if box.intersects(ref["box"])]
        for ref in on:
            ref["target"] = target
        if not on:
            links.append({"box": tuple(box), "target": target})
    return {"refs": refs, "notes": notes, "links": links}
