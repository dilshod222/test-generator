"""PDF testlarini savol va javob variantlariga ajratish.

Ikki ko'rinish o'qiladi: raqamlangan test (1. ... A) ... B) ... C) ... D) ...) va
jadval (№ | Savol | A | B | C | D | Javob). Oddiy matn matn bo'lib, formula va rasmli
qism esa PDFdagi ko'rinishi bilan rasm bo'lib olinadi.
"""
import re
import statistics
import unicodedata
from io import BytesIO

import fitz
from docx import Document
from docx.shared import Pt
from PIL import Image

from .word_question_parser import is_answer_key_heading, normalize_answer

SCALE = 3
FLOW_WIDTH = 221  # pt, taxminan 7.8 sm: ikki ustunli variantning bitta ustuni
QUESTION = re.compile(r"^(\d{1,3})[.)](?!\d)")
OPTION = {mark: re.compile(r"(?<![\w(])([A-DАБВГСД])" + re.escape(mark)) for mark in ")."}
# Har bir o'rinda ruxsat etilgan harflar: lotin, kirill (А Б С Д) va ruscha (А Б В Г).
EXPECTED = ("AА", "BБВ", "CСВ", "DДГ")
# Boshqa belgi bo'lsa, bu formula yoki buzilgan shrift bo'lishi mumkin: rasm ishonchliroq.
PLAIN = re.compile("[ -~«»×÷°±·²³¹¼½¾ʻʼ‘’‚“”„–—…№√π∞≤≥≠≈•−∠△⊥∥∈∪∩→"
                   "ЁА-яёЎўҚқҒғҲҳŞşĞğİıÇçÖöÜüŌōÑñ]*")
BRACKET_PIECES = re.compile("[\u239b-\u23b3\uf0e6-\uf0ef\uf0f6-\uf0fe]")
INVISIBLE = "\u200b\u200c\u200d\ufeff\u00ad"


class Item:
    def __init__(self, page, bbox, base, size, text="", kind="word", space=True, raised=False, chars=()):
        self.page, self.base, self.size, self.text = page, base, size, text
        self.x0, self.y0, self.x1, self.y1 = bbox
        self.kind, self.space, self.raised = kind, space, raised
        self.chars = list(chars)  # har harfning bbox'i

    cx = property(lambda self: (self.x0 + self.x1) / 2)
    cy = property(lambda self: (self.y0 + self.y1) / 2)
    height = property(lambda self: self.y1 - self.y0)

    def cut(self, start, end):
        """So'zning start..end harflari alohida element bo'ladi."""
        boxes = self.chars[start:end]
        bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        return Item(self.page, bbox, self.base, self.size, self.text[start:end], self.kind,
                    self.space or start > 0, self.raised, boxes)


class Row:
    """Bitta ko'rinadigan qator: kasr, daraja va qavslari bilan birga."""

    def __init__(self, items, base, mixed=False):
        self.items = sorted(items, key=lambda item: item.x0)
        self.base, self.mixed = base, mixed
        self.page = items[0].page
        self.x0, self.x1 = min(i.x0 for i in items), max(i.x1 for i in items)
        self.y0, self.y1 = min(i.y0 for i in items), max(i.y1 for i in items)
        self.size = max((i.size for i in items if i.kind == "word"), default=10)
        self.right = self.x1  # ustunning o'ng chegarasi, _column_rows to'ldiradi

    @property
    def text(self):
        return "".join((" " if item.space and index else "") + item.text for index, item in enumerate(self.items))


# ---------- PDFdan elementlarni olish ----------

def _page_words(page, number):
    words = []
    data = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_ACCURATE_BBOXES)
    for block in data["blocks"]:
        for line in block.get("lines", []):
            if abs(line["dir"][1]) > 0.1:
                continue
            current, space = None, True
            for span in line["spans"]:
                size, raised = span["size"], bool(span["flags"] & 1)
                for char in span["chars"]:
                    c, bbox, base = char["c"], tuple(char["bbox"]), char["origin"][1]
                    if not c.strip() or c in INVISIBLE:
                        current, space = None, True
                        continue
                    if current is not None:
                        gap = bbox[0] - current.x1
                        if gap > 0.28 * size or gap < -size or abs(base - current.base) > 0.08 * size:
                            current, space = None, gap > 0.28 * size
                    if current is None:
                        current = Item(number, bbox, base, size, "", "word", space, raised)
                        words.append(current)
                        space = False
                    current.text += c
                    current.chars.extend([bbox] * len(c))
                    current.x0, current.x1 = min(current.x0, bbox[0]), max(current.x1, bbox[2])
                    current.y0, current.y1 = min(current.y0, bbox[1]), max(current.y1, bbox[3])
                    current.size = max(current.size, size)
                    current.raised |= raised
    return words


def _join_bracket_pieces(words):
    """Katta qavs bir nechta bo'lakdan chizilgan bo'lsa, bitta baland belgi bo'ladi."""
    columns = []
    for piece in sorted((w for w in words if BRACKET_PIECES.fullmatch(w.text)), key=lambda w: w.y0):
        for previous in columns:
            if abs(previous.x0 - piece.x0) < 3 and -3 < piece.y0 - previous.y1 < 2:
                previous.x0, previous.x1 = min(previous.x0, piece.x0), max(previous.x1, piece.x1)
                previous.y1 = max(previous.y1, piece.y1)
                words.remove(piece)
                break
        else:
            columns.append(piece)


def _is_marker(word):
    return QUESTION.match(word.text) or any(pattern.search(word.text) for pattern in OPTION.values())


def _page_graphics(page, number, words, cells=None):
    """Kasr chiziqlari (bar) va rasmlar (figure). cells: jadval kataklari, ularning chegarasi rasm emas."""
    bars, figures = [], []
    area = page.rect.width * page.rect.height

    def add_figure(rect):
        rect = fitz.Rect(rect) & page.rect
        if rect.is_empty or rect.width < 10 or rect.height < 8 or rect.width * rect.height > 0.6 * area:
            return
        inside = [w for w in words if rect.x0 - 2 <= w.cx <= rect.x1 + 2 and rect.y0 - 2 <= w.cy <= rect.y1 + 2]
        if any(_is_marker(w) for w in inside):
            return  # ramka yoki fon, rasm emas
        for word in inside:
            words.remove(word)
        figures.append(Item(number, tuple(rect), rect.y1, rect.height, "\ufffc", "figure"))

    for block in page.get_text("dict", flags=fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        if block.get("type") == 1:
            add_figure(block["bbox"])
    groups = {}
    for drawing in page.get_drawings():
        rect = fitz.Rect(drawing["rect"])
        home = None
        if cells is not None:
            home = next((i for i, c in enumerate(cells) if c.x0 + 1 < rect.x0 and rect.x1 < c.x1 - 1
                         and c.y0 + 1 < rect.y0 and rect.y1 < c.y1 - 1), None)
            if home is None:
                continue
        def add_bar(x0, x1, y0, y1):
            if 2 <= x1 - x0 < 0.5 * page.rect.width:
                bars.append(Item(number, (x0, y0, x1, max(y1, y0 + 0.5)), y0, 1, "", "bar"))

        if min(rect.width, rect.height) <= 1.6:
            if rect.height <= 1.6:
                add_bar(rect.x0, rect.x1, rect.y0, rect.y1)
        elif rect.width * rect.height > 0.6 * area or drawing.get("color") is None:
            continue
        else:
            # Formula muharriri kasr chizig'i va ildizni bitta chizmada beradi.
            for piece in drawing["items"]:
                if piece[0] == "l" and abs(piece[1].y - piece[2].y) < 0.5:
                    add_bar(min(piece[1].x, piece[2].x), max(piece[1].x, piece[2].x), piece[1].y - 0.3, piece[1].y + 0.3)
            if rect.height < 60 and rect.width < 0.5 * page.rect.width:
                bars.append(Item(number, tuple(rect), rect.y1, 1, "", "mark"))
        groups.setdefault(home, []).append(drawing)
    for shapes in groups.values():
        if len(shapes) <= 3 and all(min(fitz.Rect(d["rect"]).width, fitz.Rect(d["rect"]).height) <= 1.6 for d in shapes):
            continue
        for rect in page.cluster_drawings(drawings=shapes, x_tolerance=3, y_tolerance=3):
            if rect.width > 14 and rect.height > 26:  # pastrog'i formula: ildiz yoki kasr
                before = len(figures)
                add_figure(rect)
                if len(figures) > before:
                    bars = [b for b in bars if not rect.contains(fitz.Point(b.cx, b.cy))]
    return bars, figures


# ---------- Qatorlar ----------

def _build_rows(words, bars, figures):
    """So'zlarni asos chizig'i bo'yicha guruhlaydi, kasr va darajalarni o'z qatoriga qo'shadi."""
    rows = []
    if words:
        clusters = []
        for word in sorted(words, key=lambda w: w.base):
            if clusters and word.base - clusters[-1][-1].base < max(0.6, 0.06 * word.size):
                clusters[-1].append(word)
            else:
                clusters.append([word])
        body = statistics.median(w.size for w in words)
        count = len(clusters)
        base = [statistics.median(w.base for w in c) for c in clusters]
        sizes = [statistics.median(w.size for w in c) for c in clusters]
        parent = list(range(count))
        anchored = [any(_is_marker(w) for w in c) for c in clusters]
        anchors = {i: [i] if anchored[i] else [] for i in range(count)}

        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i

        def join(a, b):
            a, b = find(a), find(b)
            if a == b or any(abs(base[x] - base[y]) > 0.35 * body for x in anchors[a] for y in anchors[b]):
                return
            parent[b] = a
            anchors[a] = anchors[a] + anchors[b]

        where = {id(w): i for i, c in enumerate(clusters) for w in c}
        for bar in bars:
            if bar.kind == "mark":
                continue
            over = [w for w in words if bar.x0 - 2 <= w.cx <= bar.x1 + 2]
            above = [w for w in over if -1.5 <= bar.y0 - w.y1 < 0.75 * w.size]
            below = [w for w in over if -1.5 <= w.y0 - bar.y1 < 0.75 * w.size]
            if not above or not below:
                continue
            # Surat va maxraj chiziqdan chiqmaydi va uning o'rtasida turadi.
            if any(w.x0 < bar.x0 - 3 or w.x1 > bar.x1 + 3 for w in above + below) or any(
                    abs(min(w.x0 for w in part) + max(w.x1 for w in part) - bar.x0 - bar.x1) > 0.3 * (bar.x1 - bar.x0) + 6
                    for part in (above, below)):
                continue
            linked = [where[id(w)] for w in above + below]
            # Kasr chizig'i asosiy qatorning o'rtasida turadi.
            linked += [i for i in range(count) if abs(bar.y0 - (base[i] - 0.27 * sizes[i])) < 0.2 * sizes[i]]
            for i in linked[1:]:
                join(linked[0], i)
        for word in words:
            if word.height > 1.5 * body:
                for i in range(count):
                    if word.y0 - 0.1 * body < base[i] - 0.25 * body < word.y1:
                        join(where[id(word)], i)
        for i in range(count - 1):  # shrift farqi tufayli ozgina siljigan bitta qator
            if base[i + 1] - base[i] < 0.2 * body and sizes[i] > 0.85 * body and sizes[i + 1] > 0.85 * body:
                join(i, i + 1)
        for small in words:  # daraja va indeks chap qo'shnisiga yopishib turadi
            if small.size > 0.88 * body and not small.raised:
                continue
            for big in words:
                if ((big.size > 1.15 * small.size or big.height > 1.5 * body)
                        and -1.5 <= small.x0 - big.x1 <= 0.35 * body
                        and big.y0 - 0.7 * small.size <= small.base <= max(big.base + 0.6 * big.size, big.y1 + 1)):
                    join(where[id(big)], where[id(small)])
        groups = {}
        for i in range(count):
            groups.setdefault(find(i), []).append(i)
        for members in groups.values():
            main = max(members, key=lambda i: (anchored[i], sum(w.x1 - w.x0 for w in clusters[i] if w.height <= 1.5 * body)))
            rows.append(Row([w for i in members for w in clusters[i]], base[main], len(members) > 1))
        for bar in bars:
            near = [r for r in rows if r.y0 - 2.5 <= bar.y1 and bar.y0 <= r.y1 + 2 and r.x0 - 3 <= bar.cx <= r.x1 + 3]
            if near:
                row = min(near, key=lambda r: abs(r.base - 0.3 * body - bar.cy))
                row.items.append(bar)
                row.items.sort(key=lambda item: item.x0)
                row.mixed = True
                row.y0, row.y1 = min(row.y0, bar.y0), max(row.y1, bar.y1)
    text_rows = list(rows)
    for figure in figures:
        near = [r for r in text_rows if figure.y0 - 3 <= r.base - 0.3 * r.size and r.base <= figure.y1 + 0.9 * r.size]
        if len(near) == 1:
            row = near[0]
            row.items.append(figure)
            row.items.sort(key=lambda item: item.x0)
            row.mixed = True
        else:
            # Bir nechta qator yonida turgan rasm savolning o'ziga tegishli.
            figure.kind = "side" if near else "figure"
            rows.append(Row([figure], min(r.base for r in near) + 0.1 if near else figure.y1, True))
    return sorted(rows, key=lambda r: r.base)


def _gutter(page, words):
    """Ikki ustun orasidagi bo'sh yo'lak markazi yoki None."""
    if len(words) < 20:
        return None
    width = page.rect.width
    limit = max(1, 0.006 * len(words))
    gaps, start, x = [], None, 0.35 * width
    while x <= 0.65 * width:
        if sum(w.x0 < x < w.x1 for w in words) <= limit:
            start = x if start is None else start
            end = x
        elif start is not None:
            gaps.append((start, end))
            start = None
        x += 1
    if start is not None:
        gaps.append((start, end))
    markers = [w for w in words if QUESTION.match(w.text)]
    for start, end in sorted((g for g in gaps if g[1] - g[0] >= 4), key=lambda g: g[0] - g[1]):
        middle = (start + end) / 2
        right = [w for w in words if w.x0 > middle]
        # O'ng ustun ham chap chetidan savollar bilan boshlansagina ikki ustun deb olinadi.
        edge = min((w.x0 for w in right), default=0)
        aligned = [w for w in markers if 0 <= w.x0 - edge < 25 and not any(
            abs(o.base - w.base) < 2 and 0 <= w.x0 - o.x1 < 6 for o in right)]
        lines = {round(w.base / 3) for w in right}
        flush = {round(w.base / 3) for w in right if w.x0 - edge < 30}
        before = {int(QUESTION.match(w.text)[1]) for w in markers if w.x0 < middle}
        follows = aligned and min(int(QUESTION.match(w.text)[1]) for w in aligned) - 1 in before
        if before and (follows or len(aligned) > 1) and len(flush) > 0.6 * len(lines):
            return middle
    return None


def _document_rows(pdf):
    pages, gutters = [], []
    for number, page in enumerate(pdf):
        words = _page_words(page, number)
        _join_bracket_pieces(words)
        bars, figures = _page_graphics(page, number, words)
        pages.append((page, words, bars, figures))
        gutters.append(_gutter(page, words))
    if not any(words for _page, words, _bars, _figures in pages):
        raise ValueError("PDF ichidan matn topilmadi. Bu skanerlangan rasm bo‘lishi mumkin. "
                         "Word fayl yoki Worddan saqlangan PDF yuklang.")
    found = [g for g in gutters if g]
    default = statistics.median(found) if len(found) >= max(1, len(pages) / 2 - 0.5) else None
    result, margins = [], {}
    for (page, words, bars, figures), gutter in zip(pages, gutters):
        gutter = gutter or default
        for column in (0, 1) if gutter else (0,):
            def mine(item):
                return not gutter or (item.x0 >= gutter - 3) == bool(column)
            rows = _build_rows([w for w in words if mine(w)], [b for b in bars if mine(b)], [f for f in figures if mine(f)])
            right = max((r.x1 for r in rows), default=0)
            for row in rows:
                row.right = right
                height = page.rect.height
                if row.y1 < 0.09 * height or row.y0 > 0.91 * height:
                    margins.setdefault((re.sub(r"\d+", "#", row.text), round(row.base / 4)), set()).add(row.page)
            if column:
                # Ustunlar ustidagi umumiy sarlavhaning o'ng yarmi savolga qo'shilmasin.
                titles = []
                for row in left_rows:
                    if QUESTION.match(row.text):
                        break
                    titles.append(row.base)
                rows = [r for r in rows if QUESTION.match(r.text) or not any(abs(r.base - t) < 1.5 for t in titles)
                        or any(q.base < r.base and QUESTION.match(q.text) for q in rows)]
            left_rows = rows
            result.extend(rows)
    repeated = {key for key, seen in margins.items() if len(seen) > 1}

    def is_margin(row):
        height = pdf[row.page].rect.height
        if not (row.y1 < 0.09 * height or row.y0 > 0.91 * height) or QUESTION.match(row.text):
            return False
        return (bool(re.fullmatch(r"\W*\d{1,3}\W*", row.text))
                or (re.sub(r"\d+", "#", row.text), round(row.base / 4)) in repeated)

    return [row for row in result if not is_margin(row)]


# ---------- Raqamlangan test ----------

def _split_options(row, mark):
    """Qatordagi so'zlarni "A)" belgilari chegarasidan kesadi: [(harf yoki None, element)]."""
    result = []
    for item in row.items:
        cursor = 0
        if item.kind == "word":
            for match in OPTION[mark].finditer(item.text):
                if match.start() > cursor:
                    result.append((None, item.cut(cursor, match.start())))
                result.append((match.group(1), item.cut(match.start(), match.end())))
                cursor = match.end()
        if cursor == 0:
            result.append((None, item))
        elif cursor < len(item.text):
            rest = item.cut(cursor, len(item.text))
            result.append((None, rest))
    return result


def _parse_plain(rows, mark):
    questions, current, heading = [], None, len(rows)
    numbers = [int(m.group(1)) for r in rows if (m := QUESTION.match(r.items[0].text if r.items else ""))]
    first = 1 if 1 in numbers else (numbers[0] if numbers else None)
    previous = None
    for index, row in enumerate(rows):
        if current and current["count"] == 4 and is_answer_key_heading(row.text):
            heading = index + 1
            break
        items = row.items
        match = QUESTION.match(items[0].text) if items[0].kind == "word" else None
        number = int(match.group(1)) if match else None
        starts = match and (
            number == first if current is None
            else current["count"] == 4 and current["number"] < number <= current["number"] + 5)
        if starts:
            current = {"number": number, "count": 0, "parts": [[] for _ in range(5)]}
            questions.append(current)
            rest = [items[0].cut(match.end(), len(items[0].text))] if match.end() < len(items[0].text) else []
            row_items = rest + items[1:]
            if not row_items:
                previous = row
                continue
            source = Row(row_items, row.base, row.mixed)
            source.right = row.right
        elif current is None:
            continue
        else:
            source = row
            if current["count"] == 4 and previous is not None and items[0].kind == "word":
                last = previous.items[-1]
                fits = last.x1 + 0.3 * row.size + (items[0].x1 - items[0].x0) < previous.right - 5
                centered = row.x0 > min(r.x0 for r in rows if r.page == row.page) + 45 and row.page == previous.page
                if fits and centered and current["parts"][4] and not any(p.search(row.text) for p in OPTION.values()):
                    continue  # savollar orasidagi bo'lim sarlavhasi
        previous = row
        target = current["count"]
        pieces = {}
        for letter, item in _split_options(source, mark):
            if letter:
                if current["count"] < 4 and letter in EXPECTED[current["count"]]:
                    current["count"] += 1
                    target = current["count"]
                    continue
                if letter in EXPECTED[0] and current["count"]:
                    if current["count"] < 4:
                        raise ValueError(f"{current['number']}-savolda {'ABCD'[current['count']]}) javobi topilmadi. "
                                         "Javoblar A), B), C), D) tartibida bo‘lsin.")
                    raise ValueError(f"{current['number']}-savoldan keyingi savolning raqami topilmadi. "
                                     "Har bir savol yangi qatordan va o‘z raqami bilan boshlansin.")
            slot = 0 if item.kind == "side" else target
            if item.kind == "figure" and len(source.items) == 1 and target == 4 and current["parts"][4]:
                slot = 0
            pieces.setdefault(slot, []).append(item)
        for slot, chunk in pieces.items():
            part = Row(chunk, source.base, source.mixed)
            part.right = source.right
            current["parts"][slot].append(part)
    for question in questions:
        for label, part in zip(("savol matni", "A) javobi", "B) javobi", "C) javobi", "D) javobi"), question["parts"]):
            if not part:
                raise ValueError(f"{question['number']}-savolda {label} topilmadi.")
    return questions, heading


def _plain_questions(pdf):
    rows = [row for row in _document_rows(pdf) if row.items]
    text = "\n".join(row.text for row in rows)
    mark = ")" if len(OPTION[")"].findall(text)) >= 4 else "."
    questions, heading = _parse_plain(rows, mark)
    if not questions:
        raise ValueError("PDF ichida raqamlangan savollar topilmadi. Savollar “1. Savol matni”, "
                         "javoblar “A) B) C) D)” ko‘rinishida bo‘lsin.")
    answers = _answer_key(rows[heading:])
    for question in questions:
        question["answer"] = answers.get(str(question["number"]), "")
    return questions


def _answer_key(rows):
    """"Javoblar" sarlavhasidan keyingi kalit: "1 C" juftliklari yoki raqamlar va ostida harflar qatori."""
    answers, numbers = {}, []
    for row in rows:
        tokens = [normalize_answer(t) or t for t in row.text.split()]
        joined = " ".join(tokens)
        if tokens and all(re.fullmatch(r"\d{1,3}", t) for t in tokens):
            numbers = tokens
        elif numbers and len(tokens) == len(numbers) and all(normalize_answer(t) for t in tokens):
            answers.update(zip(numbers, tokens))
            numbers = []
        elif re.fullmatch(r"(?:\d{1,3}\s*[-–—.):]*\s*[A-D]\b[\s;,.)|]*)+", joined):
            answers.update(re.findall(r"(\d{1,3})\s*[-–—.):]*\s*([A-D])\b", joined))
        elif answers:
            break
    return answers


# ---------- Jadval ko'rinishidagi test ----------

def _table_rows(table):
    """Jadval qatorlari; ikki chiziq orasidagi ingichka yolg'on ustunlar tashlanadi."""
    for row in table.rows:
        yield [fitz.Rect(cell) for cell in row.cells if cell and cell[2] - cell[0] > 9]


def _table_questions(pdf):
    """6 yoki 7 ustunli savol jadvali. Bunday jadval bo'lmasa None."""
    questions, header, columns, last = [], None, None, None
    for number, page in enumerate(pdf):
        if not page.get_drawings():
            continue
        for table in page.find_tables().tables:
            grid = [cells for cells in _table_rows(table) if len(cells) == columns or not columns and len(cells) in (6, 7)]
            if not grid or len(grid) < 0.5 * table.row_count or columns is None and len(grid) < 2:
                continue
            words = _page_words(page, number)
            _join_bracket_pieces(words)
            bars, figures = _page_graphics(page, number, words, [rect for cells in grid for rect in cells])
            content = []
            for cells in grid:
                parts = []
                for rect in cells:
                    def inside(item):
                        return rect.x0 <= item.cx <= rect.x1 and rect.y0 <= item.cy <= rect.y1
                    rows = _build_rows([w for w in words if inside(w)], [b for b in bars if inside(b)],
                                       [f for f in figures if inside(f)])
                    for part in rows:
                        part.right = rect.x1 - 4
                    parts.append(rows)
                content.append(parts)
            texts = [[part_text(rows).strip() for rows in parts] for parts in content]
            if columns is None:
                titles = [i for i, text in enumerate(texts[:3])
                          if all(re.match(f"[{letters}]", cell) for letters, cell in zip(EXPECTED, text[-5:-1]))]
                titled = bool(titles)
                keyed = sum(bool(normalize_answer(text[-1])) for text in texts)
                if not titled and keyed < 0.6 * len(texts):
                    continue
                columns, header = len(grid[0]), texts[titles[0] if titled else 0]
                skip = titles[0] + 1 if titled else int(not normalize_answer(texts[0][-1]))
                content, texts = content[skip:], texts[skip:]
            elif texts[0] == header and any(header):
                content, texts = content[1:], texts[1:]
            for parts, text in zip(content, texts):
                if not any(parts):
                    continue
                label = re.sub(r"\D", "", text[0]) if columns == 7 else ""
                parts, answer = parts[-6:-1], normalize_answer(text[-1])
                # Sahifa oxirida bo'lingan qatorning davomi.
                if questions and last != number and not label and not answer and not all(parts[1:]):
                    for target, rows in zip(questions[-1]["parts"], parts):
                        target.extend(rows)
                else:
                    questions.append({"number": int(label) if label else len(questions) + 1, "count": 4,
                                      "parts": parts, "answer": answer})
                last = number
    if not questions:
        return None
    seen = set()
    for question in questions:
        if question["number"] in seen:
            raise ValueError(f"{question['number']}-savol raqami takrorlangan.")
        seen.add(question["number"])
        for label, part in zip(("savol matni", "A javobi", "B javobi", "C javobi", "D javobi"), question["parts"]):
            if not part:
                raise ValueError(f"Jadvaldagi {question['number']}-savolda {label} topilmadi.")
    return questions


def read_pdf_questions(pdf):
    return _table_questions(pdf) or _plain_questions(pdf)


# ---------- Word katagiga yozish ----------

def _breaks_after(row, following):
    """Keyingi so'z shu qatorga sig'ardi, demak qator ataylab tugatilgan."""
    first = following.items[0]
    return row.x1 + 0.3 * row.size + (first.x1 - first.x0) < row.right - 4


def part_text(rows):
    text = ""
    for index, row in enumerate(rows):
        if index:
            text += "\n" if _breaks_after(rows[index - 1], row) else " "
        text += row.text
    return text


def _is_plain(rows):
    return all(not row.mixed and all(i.kind == "word" and not i.raised and PLAIN.fullmatch(i.text) for i in row.items)
               for row in rows)


def _boxes(row):
    """Qatorni bo'linmaydigan bo'laklarga ajratadi: so'z, kasr, qavsli ifoda."""
    boxes = []
    for item in row.items:
        if boxes and item.x0 < boxes[-1][1] + 0.12 * row.size:
            boxes[-1][0].append(item)
            boxes[-1][1] = max(boxes[-1][1], item.x1)
        else:
            boxes.append([[item], item.x1])
    return [items for items, _right in boxes]


def _render(rows, pixmaps):
    """Bo'laklarni variant ustuni kengligiga qayta terib, bitta rasm qiladi."""
    lines, line, width = [], [], 0
    for index, row in enumerate(rows):
        previous_right = None
        for items in _boxes(row):
            x0, x1 = min(i.x0 for i in items), max(i.x1 for i in items)
            gap = 0 if not line else (0.3 * row.size if previous_right is None else min(x0 - previous_right, 1.5 * row.size))
            if line and width + gap + x1 - x0 > FLOW_WIDTH:
                lines.append(line)
                line, width, gap = [], 0, 0
            line.append((width + gap, items, x0, row.base))
            width += gap + x1 - x0
            previous_right = x1
        if line and index + 1 < len(rows) and (_breaks_after(row, rows[index + 1]) or rows[index + 1].items[0].kind != "word"):
            lines.append(line)
            line, width = [], 0
    if line:
        lines.append(line)
    total = max(x + max(i.x1 for i in items) - left for ln in lines for x, items, left, _b in ln) + 2
    heights = []
    for ln in lines:
        up = max(base - i.y0 for _x, items, _l, base in ln for i in items)
        down = max(i.y1 - base for _x, items, _l, base in ln for i in items)
        heights.append((max(up, 0) + 1, max(down, 0) + 1))
    gap = 2.5
    height = sum(u + d for u, d in heights) + gap * (len(lines) - 1)
    canvas = Image.new("RGB", (max(1, round(total * SCALE)), max(1, round(height * SCALE))), "white")
    y = 0
    for ln, (up, down) in zip(lines, heights):
        for x, items, left, base in ln:
            for item in items:
                image = pixmaps(item.page)
                pad = 0.5
                box = (round((item.x0 - pad) * SCALE), round((item.y0 - pad) * SCALE),
                       round((item.x1 + pad) * SCALE) + 1, round((item.y1 + pad) * SCALE) + 1)
                box = (max(0, box[0]), max(0, box[1]), min(image.width, box[2]), min(image.height, box[3]))
                piece = image.crop(box)
                position = (round((x + item.x0 - left + 1 - pad) * SCALE), round((y + up + item.y0 - base - pad) * SCALE))
                # Yonma-yon belgilar bir-birini oq fon bilan yopmasin.
                canvas.paste(piece, position, piece.convert("L").point(lambda v: 255 if v < 250 else 0))
        y += up + down + gap
    output = BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    output.seek(0)
    return output, total


def _fill(cell, rows, pixmaps):
    paragraph = cell.paragraphs[0]
    if _is_plain(rows):
        for index, line in enumerate(part_text(rows).split("\n")):
            run = (paragraph if index == 0 else cell.add_paragraph()).add_run(unicodedata.normalize("NFC", line))
            run.font.size = Pt(max(9, min(12, round(rows[0].size))))
            run.font.name = "Times New Roman"
        return
    image, width = _render(rows, pixmaps)
    paragraph.add_run().add_picture(image, width=Pt(min(width, FLOW_WIDTH)))


def parse_questions_from_pdf(file_path):
    try:
        pdf = fitz.open(file_path)
    except Exception as error:
        raise ValueError("PDF faylni ochib bo‘lmadi. Fayl shikastlanmaganini tekshiring.") from error
    with pdf:
        if pdf.needs_pass:
            raise ValueError("Parol bilan himoyalangan PDFni o‘qib bo‘lmaydi. Parolsiz nusxasini yuklang.")
        questions = read_pdf_questions(pdf)
        images = {}

        def pixmaps(number):
            if number not in images:
                pixmap = pdf[number].get_pixmap(matrix=fitz.Matrix(SCALE, SCALE), alpha=False)
                images[number] = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            return images[number]

        table = Document().add_table(rows=0, cols=5)
        parsed = []
        for index, question in enumerate(questions, 1):
            cells = table.add_row().cells
            for cell, rows in zip(cells, question["parts"]):
                _fill(cell, rows, pixmaps)
            parsed.append({
                "source_row": index,
                "source_id": f"pdf-{index}",
                "source_number": str(question["number"]),
                "source_file": "",
                "question_cell": cells[0],
                "options": [{"original_label": label, "cell": cell} for label, cell in zip("ABCD", cells[1:])],
                # Kalit bo'lmasa, javoblar keyin "Javoblarni kiritish" sahifasida to'ldiriladi.
                "correct_original_label": question["answer"],
            })
        return parsed
