"""Footnotes: the markers in the text (small raised numbers or symbols), what
each one is about (a word, a sentence or the whole paragraph), and its note.

Boxes are (x0, y0, x1, y1) in points on the page as shown, turned pages included.
"""

import re
from collections import Counter

import pymupdf

MARK = re.compile(r"\d{1,3}|[*†‡§¶]{1,3}")
RAISED_MARK = re.compile(rf"{MARK.pattern}|[ivx]{{1,5}}")  # lower-case roman numerals only when raised
TRAILING_MARK = re.compile(rf"(?:{RAISED_MARK.pattern})$")
SHORT_NUMBER = re.compile(r"\d{1,2}")  # italic, or smaller and stuck to a word: a marker even on the line
# "truths.1" or "it,"5": a number at the text's own size after a word's punctuation
# (scans and some fonts set markers so), not "p.3" or "1.5".
GLUED = re.compile(r"[^\d]*?([^\W\d_]{2,})[.,;:!?’”'\")\]]{1,2}(\d{1,2})")
ABBREVIATIONS = {"pp", "vol", "vols", "no", "nos", "ch", "chap", "fig", "figs", "sec", "art", "ed", "eds",
                 "nn", "ll", "vv", "cf", "op", "cit", "para", "bd", "id", "ff", "fn", "nr", "st", "ps", "col"}
# "2. ", "3 " or "11Ibid." starting a note in small print; not "1990", "3rd", "1.5", "289;" or "155–60".
PLAIN_NOTE = re.compile(r"(\d{1,3}|[*†‡§¶]{1,3})(?:[.)](?!\d)|(?![\d.,;:–-]|st|nd|rd|th))")
SENTENCE_END = (".", "!", "?")
CLOSING = "\"'”’)]»"
SMALL = 0.85  # a marker is at most this size of its line's text
RISE = 0.15  # and sits at least this much of that size above the line
SMALLER = 0.9  # a marker on the line, stuck to a word, is at most this size of the line's text
SMALL_PRINT = 0.95  # notes are set at most this size of the body text


def is_raised(span, line):
    if span["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT:
        return True
    main = max(line["spans"], key=lambda s: s["size"])
    rise = main["origin"][1] - span["origin"][1]
    return span["size"] <= SMALL * main["size"] and rise >= RISE * main["size"]


def is_math(before, after):
    """Whether a raised number between these texts of its line is a power or
    a fraction ("x²", "(2 × 1)²", "½"), not a marker."""
    word = before.split()[-1] if before.strip() and not before[-1].isspace() else ""
    letters = sum(char.isalpha() for char in word)
    return after.startswith(("⁄", "/")) or bool(word) and (word[-1].isdigit() or letters < 2)


def is_stuck_small(line, index):
    """Whether span `index` of a line is a smaller number stuck to the word
    before it ("pleasure.11"), not lowered like a subscript; or one at the
    text's size in another font after a word ("worlds5")."""
    span, spans = line["spans"][index], line["spans"]
    if index == 0 or not SHORT_NUMBER.fullmatch(span["text"]) or spans[index - 1]["text"][-1:].isspace():
        return False
    main = max(spans, key=lambda s: s["size"])
    if span["font"] != spans[index - 1]["font"] and spans[index - 1]["text"][-2:].isalpha():
        return True
    return span["size"] <= SMALLER * main["size"] and span["origin"][1] <= main["origin"][1] + 0.05 * main["size"]


def text_size(spans):
    """The size most of the spans' letters are set in (the median by letter)."""
    sizes = sorted(span["size"] for span in spans for _ in span["text"].strip())
    return sizes[len(sizes) // 2] if sizes else 0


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
    sizes, spans, lines, marks = Counter(), [], [], []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            texts = [span["text"] for span in line["spans"]]
            lines.append((pymupdf.Rect(line["bbox"]), text_size(line["spans"]), any(map(str.isalpha, "".join(texts)))))
            for index, span in enumerate(line["spans"]):
                text = span["text"].strip()
                sizes[round(span["size"], 1)] += len(text)
                spans.append((pymupdf.Rect(span["bbox"]), span["size"]))
                before = "".join(texts[:index])
                raised = RAISED_MARK.fullmatch(text) and is_raised(span, line)
                italic = span["flags"] & pymupdf.TEXT_FONT_ITALIC and SHORT_NUMBER.fullmatch(text)
                if (raised or italic or is_stuck_small(line, index)) and not (
                    text[0] in "0123456789ivx" and is_math(before, "".join(texts[index + 1 :]).lstrip())
                ):
                    # A raised mark starting a line in small print starts a note.
                    rest = text_size(line["spans"][index + 1 :]) if raised and not before.strip() else None
                    marks.append((pymupdf.Rect(span["bbox"]), text, bool(raised), rest))
    body = body or (sizes.most_common(1)[0][0] if sizes else 0)

    # Markers at the text's own size sit inside their word's span: an asterisk
    # ("sat*"), or a number after punctuation ("truths.1"). Not "*word*"
    # (emphasis), nor a lone "*" starting a line (a bullet) or among others
    # ("* * *", a section break).
    for index, (x0, y0, x1, y1, text, block, line, _) in enumerate(words):
        glued = GLUED.fullmatch(text)
        if glued and glued.group(1).lower() not in ABBREVIATIONS:
            mark = glued.group(2)
        else:
            stars = len(text) - len(text.rstrip("*"))
            if not 1 <= stars <= 3 or text.startswith("*") and stars < len(text):
                continue
            if stars == len(text) and (
                index == 0 or words[index - 1][5:7] != (block, line) or not words[index - 1][4].strip("*")
            ):
                continue
            mark = "*" * stars
        box = pymupdf.Rect(x1 - (x1 - x0) * len(mark) / len(text), y0, x1, y1)
        if not any(box.intersects(rect) for rect, *_ in marks):  # not already found raised
            marks.append((box, mark, False, None))

    def word_at(point):
        for index, word in enumerate(words):
            if word[0] <= point.x <= word[2] and word[1] <= point.y <= word[3]:
                return index
        return None

    def size_at(word):
        middle = pymupdf.Point((word[0] + word[2]) / 2, (word[1] + word[3]) / 2)
        return next((size for rect, size in spans if middle in rect), body)

    def text_below(word):
        """Whether text at body size lies below a word, across it: a page's
        notes come after its text."""
        return any(
            rect.y0 >= word[3] and rect.x0 <= word[2] and rect.x1 >= word[0] and has_letters and size >= SMALL_PRINT * body
            for rect, size, has_letters in lines
        )

    blocks = {}  # block number -> indexes of its words
    for index, word in enumerate(words):
        blocks.setdefault(word[5], []).append(index)

    refs, starts = [], {}  # starts: block -> [(word index, mark, box, length of the mark in the word)]
    for rect, mark, raised, rest in marks:
        index = word_at(rect.tl + (rect.br - rect.tl) * 0.5)
        if index is None:
            continue
        word, block = words[index][4], words[index][5]
        in_block = blocks[block]
        if word.startswith(mark) and (index == in_block[0] or rest is not None and rest < SMALL_PRINT * body):
            if raised:  # starts its block or a line of small print: a note. An italic number there is more likely a page number.
                starts.setdefault(block, []).append((index, mark, tuple(rect), len(mark)))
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
        if block in starts:
            continue
        right = max(words[i][2] for i in indexes)
        found = []
        for position, i in enumerate(indexes):
            word = words[i]
            plain = PLAIN_NOTE.match(word[4])
            if not plain:
                continue
            if position:
                previous = words[indexes[position - 1]]
                if previous[6] == word[6]:
                    continue  # not starting a line
                if not ends_sentence(previous[4]) and previous[2] > right - body:
                    continue  # the line before runs on to this one: "S." then "27."
            line = [w for w in words if w[5:7] == word[5:7]]
            if text_size([{"size": size_at(w), "text": w[4]} for w in line]) >= SMALL_PRINT * body or text_below(word):
                continue
            mark = plain.group(1)
            if found and mark.isdigit() and found[-1][1].isdigit() and int(mark) != int(found[-1][1]) + 1:
                continue  # numbers count up within a block: "12 vols." on a wrapped line is no note
            # The marker's share of the word's width: "11" of "11Ibid.,".
            x1 = word[0] + (word[2] - word[0]) * plain.end() / len(word[4])
            found.append((i, mark, (word[0], word[1], x1, word[3]), plain.end()))
        if found:
            starts[block] = found

    notes = []
    for block, found in starts.items():
        indexes = blocks[block]
        found.sort()
        for number, (i, mark, box, prefix) in enumerate(found):
            end = indexes.index(found[number + 1][0]) if number + 1 < len(found) else len(indexes)
            own = indexes[indexes.index(i) : end]
            first = words[i][4][prefix:]
            text = " ".join(([first] if first else []) + [words[j][4] for j in own[1:]]).strip()
            if any(map(str.isalpha, text)):  # not "3 5 7 9 10 8 6 4 2", a printer's line
                notes.append({"mark": mark, "box": box, "area": line_boxes([words[j] for j in own]), "text": text})

    turn = page.rotation_matrix

    def shown(box):
        return tuple(pymupdf.Rect(box) * turn)

    for note in notes:
        note["box"] = shown(note["box"])
        note["area"] = [shown(box) for box in note["area"]]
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
