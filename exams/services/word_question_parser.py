"""Read table and numbered DOCX tests without flattening equations or pictures."""
import re
import hashlib
from copy import deepcopy

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

LABELS = "ABCD"
# Question starts remain at paragraph/line boundaries. Whitespace after the
# number is optional, including when the stem begins with a number or equation.
QUESTION = re.compile(r"(?:^|\n)[ \t\u00a0]*(\d+)[.)][ \t\u00a0]*")
OPTION = re.compile(r"(?<!\w)([ABCDАБСД])\)[ \t]*")
DATE_LINE = re.compile(r"[ \t]*(?:\d{1,2}[./-]){2}\d{4}(?:\s*yil)?[ \t]*", re.IGNORECASE)
ATOMIC = {qn("m:oMath"), qn("m:oMathPara"), qn("w:drawing"), qn("w:pict"), qn("w:object")}
MATH_CONTAINERS = {qn("m:oMath"), qn("m:oMathPara"), qn("m:r")}
MATH_OPTION = re.compile(r"(?<!\S)([ABCDАБСД])\)[ \t\u00a0]*")
OPTION_BREAKS = {qn("w:br"), qn("w:cr")}
OPTION_BREAK_WRAPPERS = {qn("w:r"), qn("w:hyperlink"), qn("w:smartTag"), qn("w:customXml")}


def trim_option_edge_breaks(node, reverse=False):
    """Remove stray soft line breaks at the outside edge of an answer option."""
    children = list(node)
    if reverse:
        children.reverse()
    changed = False
    for child in children:
        if child.tag.endswith("Pr") or child.tag in {
            qn("w:proofErr"), qn("w:bookmarkStart"), qn("w:bookmarkEnd")
        }:
            continue
        if child.tag in OPTION_BREAKS:
            node.remove(child)
            changed = True
            continue
        if child.tag in OPTION_BREAK_WRAPPERS and trim_option_edge_breaks(child, reverse):
            changed = True
            continue
        break
    return changed


def normalize_option_spacing(cell):
    """Use single spacing for A-D and discard empty line breaks at their edges."""
    for paragraph in cell.paragraphs:
        trim_option_edge_breaks(paragraph._p)
        trim_option_edge_breaks(paragraph._p, reverse=True)
        paragraph_format = paragraph.paragraph_format
        paragraph_format.space_before = Pt(0)
        paragraph_format.space_after = Pt(0)
        paragraph_format.line_spacing = 1.0


def math_marker_text(node):
    """Expose top-level math runs only; fractions, powers, etc. stay atomic."""
    if node.tag.endswith("Pr"):
        return ""
    if node.tag == qn("m:t"):
        return node.text or ""
    if node.tag in MATH_CONTAINERS:
        return "".join(math_marker_text(child) for child in node)
    return "\ufffc"


def slice_math_xml(node, start, end):
    text = math_marker_text(node)
    if end <= 0 or start >= len(text) or not text:
        return None
    if start <= 0 and end >= len(text):
        return deepcopy(node)
    result = deepcopy(node)
    if node.tag == qn("m:t"):
        result.text = text[max(0, start):end]
        result.set(qn("xml:space"), "preserve")
        return result
    for child in list(result):
        result.remove(child)
    offset = 0
    for child in node:
        if child.tag.endswith("Pr"):
            result.append(deepcopy(child))
            continue
        length = len(math_marker_text(child))
        selected = slice_math_xml(child, start - offset, end - offset)
        if selected is not None:
            result.append(selected)
        offset += length
    return result


def expand_math_option_markers(paragraph):
    """Move OMML A)-D) labels into text in a parsing copy, keeping math XML.

    Labels inside a fraction/matrix/power or in f(A) are not delimiters.
    Embedded Equation.3 objects and images are deliberately left unchanged.
    """
    element = deepcopy(paragraph._p)
    changed = False
    for math in list(element):
        if math.tag not in {qn("m:oMath"), qn("m:oMathPara")}:
            continue
        text = math_marker_text(math)
        markers = list(MATH_OPTION.finditer(text))
        if not markers:
            continue
        pieces, cursor = [], 0
        for marker in markers:
            if text[cursor:marker.start()].strip():
                pieces.append(slice_math_xml(math, cursor, marker.start()))
            run = OxmlElement("w:r")
            label = OxmlElement("w:t")
            label.set(qn("xml:space"), "preserve")
            label.text = marker.group(1) + ") "
            run.append(label)
            pieces.append(run)
            cursor = marker.end()
        if text[cursor:].strip():
            pieces.append(slice_math_xml(math, cursor, len(text)))
        index = element.index(math)
        element.remove(math)
        for piece in pieces:
            element.insert(index, piece)
            index += 1
        changed = True
    return Paragraph(element, paragraph._parent) if changed else paragraph


def normalize_answer(value):
    value = str(value or "").strip().upper().rstrip(".)").strip()
    return {"А": "A", "Б": "B", "С": "C", "Д": "D"}.get(value, value) if value in "ABCDАБСД" and value else ""


def visible_text(node):
    if node.tag in ATOMIC:
        return "\ufffc"
    if node.tag == qn("w:t"):
        return node.text or ""
    if node.tag == qn("w:tab"):
        return "\t"
    if node.tag in {qn("w:br"), qn("w:cr")}:
        return "\n"
    if node.tag.endswith("Pr"):
        return ""
    return "".join(visible_text(child) for child in node)


def slice_xml(node, start, end):
    """Clone a character interval, retaining XML ancestors and run formatting."""
    text = visible_text(node)
    if end <= 0 or start >= len(text) or not text:
        return None
    if start <= 0 and end >= len(text):
        return deepcopy(node)
    copy = deepcopy(node)
    if node.tag == qn("w:t"):
        copy.text = text[max(start, 0):end]
        copy.set(qn("xml:space"), "preserve")
        return copy
    for child in list(copy):
        copy.remove(child)
    offset = 0
    for child in node:
        if child.tag.endswith("Pr"):
            copy.append(deepcopy(child))
            continue
        length = len(visible_text(child))
        selected = slice_xml(child, start - offset, end - offset)
        if selected is not None:
            copy.append(selected)
        offset += length
    return copy


def append_fragment(cell, paragraph, start, end):
    part = slice_xml(paragraph._p, start, end)
    if part is None or not visible_text(part).strip():
        return
    for properties in part.findall(qn("w:pPr")):
        for item in list(properties):
            if item.tag in {qn("w:numPr"), qn("w:sectPr")}:
                properties.remove(item)
    if len(cell.paragraphs) == 1 and not visible_text(cell.paragraphs[0]._p):
        cell._tc.remove(cell.paragraphs[0]._p)
    cell._tc.append(part)


def auto_marker(paragraph, counters):
    """Return visible markers for Word question, option and inner lists."""
    num_pr = paragraph._p.pPr.numPr if paragraph._p.pPr is not None else None
    if num_pr is None:
        style = paragraph.style
        while style is not None and num_pr is None:
            props = style.element.find(qn("w:pPr"))
            num_pr = props.find(qn("w:numPr")) if props is not None else None
            style = style.base_style
    if num_pr is None or num_pr.find(qn("w:numId")) is None:
        return ""
    num_id = num_pr.find(qn("w:numId")).get(qn("w:val"))
    level = num_pr.find(qn("w:ilvl"))
    level = level.get(qn("w:val")) if level is not None else "0"
    root = paragraph.part.numbering_part.element
    nums = root.xpath(f'./w:num[@w:numId="{num_id}"]')
    if not nums:
        return ""
    abstract_id = nums[0].find(qn("w:abstractNumId")).get(qn("w:val"))
    levels = root.xpath(f'./w:abstractNum[@w:abstractNumId="{abstract_id}"]/w:lvl[@w:ilvl="{level}"]')
    if not levels:
        return ""
    item = levels[0]
    overrides = nums[0].xpath(f'./w:lvlOverride[@w:ilvl="{level}"]')
    start = item.find(qn("w:start"))
    start = int(start.get(qn("w:val"))) if start is not None else 1
    if overrides:
        override = overrides[0].find(qn("w:startOverride"))
        if override is not None:
            start = int(override.get(qn("w:val")))
        replacement = overrides[0].find(qn("w:lvl"))
        if replacement is not None:
            item = replacement
    fmt = item.find(qn("w:numFmt"))
    fmt = fmt.get(qn("w:val")) if fmt is not None else ""
    if fmt not in {"decimal", "upperLetter", "lowerLetter"}:
        raise ValueError("Avtomatik ro'yxatda 1. yoki A) raqamlashdan foydalaning.")
    # Word often stores question numbers and A-D options as levels of one
    # multilevel list. Reset nested option counters when a new numbered
    # question starts, so each question's first option is read as A) again.
    if level == "0" and fmt == "decimal":
        for counter_key in list(counters):
            if counter_key[0] == num_id and int(counter_key[1]) > 0:
                counters.pop(counter_key, None)
    key = (num_id, level)
    value = counters.get(key, start - 1) + 1
    counters[key] = value
    if fmt == "decimal":
        template = item.find(qn("w:lvlText"))
        template = template.get(qn("w:val"), "") if template is not None else ""
        suffix = ")" if template.endswith(")") else "."
        return f"{value}{suffix} "
    if fmt == "lowerLetter":
        # a..z, aa..az etc. These are stem text, never answer options.
        letters = ""
        remaining = value
        while remaining > 0:
            remaining, digit = divmod(remaining - 1, 26)
            letters = chr(ord("a") + digit) + letters
        return f"{letters}) "
    if not 1 <= value <= 4:
        raise ValueError("Javob variantlarini har savolda A) dan qayta boshlang.")
    return f"{LABELS[value - 1]}) "


def question_record(cells, source_row, number, answer=""):
    if any(not visible_text(cell._tc).strip() for cell in cells[:5]):
        raise ValueError(f"{number}-savolda matn yoki A–D javoblaridan biri bo'sh.")
    for cell in cells[1:5]:
        normalize_option_spacing(cell)
    return {"source_row": source_row, "source_id": str(source_row), "source_number": str(number),
            "source_file": "", "question_cell": cells[0],
            "options": [{"original_label": label, "cell": cell} for label, cell in zip(LABELS, cells[1:5])],
            "correct_original_label": answer}


def parse_table(table):
    headers = table.rows[0].cells
    offset = 1 if len(headers) >= 7 else 0
    questions = []
    numbers = set()
    for row_index, row in enumerate(table.rows[1:], 2):
        cells = row.cells[offset:]
        if not any(visible_text(cell._tc).strip() for cell in cells):
            continue
        if len(cells) < 6:
            raise ValueError(f"{row_index}-qatorda 6 ta mazmun ustuni kerak.")
        raw_answer = cells[5].text.strip()
        answer = normalize_answer(raw_answer)
        if raw_answer and not answer:
            raise ValueError(f"{row_index}-qatordagi kalit A, B, C, D yoki bo'sh bo'lishi kerak.")
        number = row.cells[0].text.strip().rstrip(".)") if offset else str(len(questions) + 1)
        number = number or str(len(questions) + 1)
        if number in numbers:
            raise ValueError(f"{number}-savol raqami takrorlangan.")
        numbers.add(number)
        questions.append(question_record(cells, row_index, number, answer))
    if not questions:
        raise ValueError("Word jadvalida savollar topilmadi.")
    return questions


def trailing_answer_tables(document):
    """Return tables placed after the final question's D) answer line."""
    body_blocks = list(document.element.body)
    # An answer-key heading may be followed by worked solutions containing
    # numbered lines and A)-D) labels. Those lines are outside the test.
    for index, block in enumerate(body_blocks):
        if block.tag != qn("w:p") or not is_answer_key_heading(visible_text(block)):
            continue
        tables = []
        for following in body_blocks[index + 1:]:
            if following.tag == qn("w:p") and visible_text(following).strip():
                break
            if following.tag == qn("w:tbl"):
                from docx.table import Table
                table = Table(following, document)
                if extract_answer_key_table(table):
                    tables.append(following)
        if tables:
            return tables
    last_question_index = None
    for index, block in enumerate(body_blocks):
        if block.tag != qn("w:p"):
            continue
        paragraph = Paragraph(block, document._body)
        paragraph = expand_math_option_markers(paragraph)
        if QUESTION.match(visible_text(paragraph._p)):
            last_question_index = index

    if last_question_index is None:
        return []

    last_option_d_index = None
    # The final question and its D) option may be in the same paragraph.
    # Include that paragraph so a key table immediately after it is still
    # recognized and excluded from the question body.
    for index in range(last_question_index, len(body_blocks)):
        block = body_blocks[index]
        if block.tag != qn("w:p"):
            continue
        paragraph = Paragraph(block, document._body)
        paragraph = expand_math_option_markers(paragraph)
        if any(normalize_answer(match.group(1)) == "D" for match in OPTION.finditer(visible_text(paragraph._p))):
            last_option_d_index = index

    if last_option_d_index is None:
        return []
    return [
        block for index, block in enumerate(body_blocks)
        if index > last_option_d_index and block.tag == qn("w:tbl")
    ]


def is_answer_key_heading(text):
    return bool(re.fullmatch(
        r"\s*(?:javoblar\s+kaliti|javoblar|javoblar\s+jadvali|answer\s+key)\s*[:.]?\s*",
        text, re.IGNORECASE,
    ))


def extract_answer_key_table(table):
    """Read common two-column answer tables such as Savol raqami | Javoblar."""
    rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
    if not rows:
        return {}

    def question_number(value):
        match = re.fullmatch(r"\s*(\d{1,3})(?:\s*[.)])?\s*", str(value or ""))
        return match.group(1) if match else ""

    def key_value(value):
        return normalize_answer(value)

    answer_map = {}
    header_index = None
    number_column = answer_column = None
    for row_index, row in enumerate(rows[:2]):
        normalized = [re.sub(r"[^a-zа-яё0-9]+", "", value.casefold()) for value in row]
        number_matches = [
            i for i, value in enumerate(normalized)
            if "savol" in value or value in {"raqam", "tr"} or row[i].strip().casefold() in {"№", "no", "t/r"}
        ]
        answer_matches = [i for i, value in enumerate(normalized) if "javob" in value or "kalit" in value]
        if number_matches and answer_matches:
            header_index = row_index
            number_column = number_matches[0]
            answer_column = answer_matches[0]
            break

    if header_index is not None:
        for row in rows[header_index + 1:]:
            if max(number_column, answer_column) >= len(row):
                continue
            number = question_number(row[number_column])
            answer = key_value(row[answer_column])
            if number and answer:
                answer_map[number] = answer
        return answer_map

    # Odatdagi ikki ustunli kalit jadvali: 1 | C, 2 | A, ...
    for row in rows:
        if len(row) < 2:
            continue
        number = question_number(row[0])
        answer = key_value(row[1])
        if number and answer:
            answer_map[number] = answer
    if answer_map:
        return answer_map

    # Gorizontal jadval: birinchi qatorda savol raqamlari, ikkinchisida javoblar.
    if len(rows) >= 2 and len(rows[0]) == len(rows[1]):
        for number_text, answer_text in zip(rows[0], rows[1]):
            number = question_number(number_text)
            answer = key_value(answer_text)
            if number and answer:
                answer_map[number] = answer
    return answer_map


def parse_plain(document, ignored_tables=None):
    # Keep the source block order. Floating diagrams can be represented by
    # Word as a layout table between a question stem and its answer choices.
    ignored_tables = list(ignored_tables or [])
    source_blocks = [
        block for block in document.element.body
        if block.tag in {qn("w:p"), qn("w:tbl")}
        and not (block.tag == qn("w:tbl") and any(block == table for table in ignored_tables))
    ]
    # Same part: relationships to formulas/images remain valid when cells are copied.
    table = document.add_table(rows=0, cols=5)
    questions, counters, numbers = [], {}, set()
    current = None
    target = 0
    for block in source_blocks:
        if (ignored_tables and block.tag == qn("w:p")
                and is_answer_key_heading(visible_text(block))):
            break
        if block.tag == qn("w:tbl"):
            # Non-test layout tables are illustrations. Keep them with the
            # current question instead of trying to parse their drawing text.
            if current is not None:
                cell = current["cells"][0]
                if len(cell.paragraphs) == 1 and not visible_text(cell.paragraphs[0]._p).strip():
                    cell._tc.remove(cell.paragraphs[0]._p)
                cell._tc.append(deepcopy(block))
                cell._tc.append(OxmlElement("w:p"))
            continue

        paragraph = Paragraph(block, document._body)
        paragraph = expand_math_option_markers(paragraph)
        prefix = auto_marker(paragraph, counters)
        if prefix:
            # Make automatic markers explicit before slicing. Inner 1)/a)
            # markers must survive removal of Word's numbering properties.
            element = deepcopy(paragraph._p)
            run = OxmlElement("w:r")
            text_node = OxmlElement("w:t")
            text_node.set(qn("xml:space"), "preserve")
            text_node.text = prefix
            run.append(text_node)
            element.insert(1 if element.find(qn("w:pPr")) is not None else 0, run)
            paragraph = Paragraph(element, paragraph._parent)
        combined = visible_text(paragraph._p)
        # A drawing-only paragraph (including a Text Box) belongs to the
        # current question as a visual object, not as text to parse.
        if current is not None and not combined.replace("\ufffc", "").strip():
            append_fragment(current["cells"][0], paragraph, 0, len(combined))
            continue
        if current is not None and target == 4 and DATE_LINE.fullmatch(combined.strip()):
            continue
        matches = [(m.start(), m.end(), "q", m.group(1)) for m in QUESTION.finditer(combined)]
        matches += [(m.start(), m.end(), "o", normalize_answer(m.group(1))) for m in OPTION.finditer(combined)]
        matches.sort()
        cursor = 0
        for start, end, kind, value in matches:
            if kind == "q":
                marker = combined[start:end].strip()
                line_end = combined.find("\n", end)
                line = combined[start:line_end if line_end >= 0 else len(combined)].strip()
                if DATE_LINE.fullmatch(line):
                    continue
                if current is not None and target < 4 and marker.endswith(")"):
                    # Until A-D are complete, numbered parenthesized items
                    # belong to the current question (or its option text).
                    continue
            if current is not None:
                append_fragment(current["cells"][target], paragraph, cursor, start)
            if kind == "q":
                if current is not None and target != 4:
                    raise ValueError(f"{current['number']}-savolda A), B), C), D) to'liq bo'lishi kerak.")
                if value in numbers:
                    raise ValueError(f"{value}-savol raqami takrorlangan.")
                numbers.add(value)
                current = {"cells": table.add_row().cells, "number": value}
                questions.append(current)
                target = 0
            elif current is None:
                raise ValueError("Javoblardan oldin savol raqamini yozing: 1. Savol matni.")
            else:
                expected = LABELS[target] if target < 4 else None
                if value != expected:
                    raise ValueError(f"{current['number']}-savolda javoblar A), B), C), D) tartibida bo'lishi kerak.")
                target += 1
            cursor = end
        if current is not None:
            append_fragment(current["cells"][target], paragraph, cursor, len(combined))
    if not questions:
        raise ValueError("Savollar topilmadi. Jadval yoki '1. Savol ... A) ... B) ... C) ... D) ...' formatini yuklang.")
    if target != 4:
        raise ValueError(f"{current['number']}-savolda barcha A–D variantlarini kiriting.")

    # Ba'zi Word fayllarida grafik savol matnidan alohida, matn ichidagi
    # joylashuv (floating anchor) sifatida saqlanadi. XML bo'yicha oldingi
    # savol paragrafiga birikib qolgan chizmani ichidagi yozuvlardan topamiz.
    question_texts = {
        item["number"]: " ".join(visible_text(item["cells"][0]._tc).casefold().split())
        for item in questions
    }
    for source_question in questions:
        source_cell = source_question["cells"][0]
        for drawing in list(source_cell._tc.xpath(".//w:drawing")):
            drawing_text = " ".join(
                (node.text or "").casefold()
                for node in drawing.xpath(".//w:txbxContent//w:t")
            )
            tokens = [token for token in re.findall(r"[a-z'’]+", drawing_text) if len(token) >= 3]
            if not tokens:
                continue

            scores = {}
            for number, text in question_texts.items():
                words = re.findall(r"[a-z'’]+", text)
                scores[number] = sum(
                    1 for token in set(tokens)
                    if any(word.startswith(token) or token.startswith(word) for word in words)
                )
            best_score = max(scores.values(), default=0)
            best = [number for number, score in scores.items() if score == best_score and score > 0]
            if len(best) != 1 or best[0] == source_question["number"]:
                continue

            target_question = next(item for item in questions if item["number"] == best[0])
            parent = drawing.getparent()
            if parent is None:
                continue
            parent.remove(drawing)
            # Asl sahifa koordinatalarini olib tashlab, chizmani savol ichida
            # matn bilan ketma-ket joylashtiramiz.
            for anchor in drawing.xpath("./wp:anchor"):
                anchor.tag = qn("wp:inline")
            paragraph = OxmlElement("w:p")
            run = OxmlElement("w:r")
            run.append(drawing)
            paragraph.append(run)
            target_question["cells"][0]._tc.append(paragraph)

    return [question_record(q["cells"], i + 2, q["number"]) for i, q in enumerate(questions)]


def parse_questions(file_path):
    document = Document(file_path)
    trailing_tables = trailing_answer_tables(document)
    answer_keys = {}
    for table in document.tables:
        if any(table._tbl == trailing for trailing in trailing_tables):
            answer_keys.update(extract_answer_key_table(table))

    question_tables = [table for table in document.tables if table.rows and len(table.rows[0].cells) in (6, 7)
                       and not any(table._tbl == trailing for trailing in trailing_tables)]
    if question_tables:
        questions = parse_table(question_tables[0])
    else:
        questions = parse_plain(document, ignored_tables=trailing_tables)

    for question in questions:
        answer = answer_keys.get(str(question.get("source_number", "")))
        if answer:
            question["correct_original_label"] = answer
    return questions

VARIANT_HEADER_START = re.compile(r"^\s*Variant\s+(\d+)\b(.*)$", re.IGNORECASE)
VARIANT_ID = re.compile(r"[-–—]\s*ID\s+(\d+)\b", re.IGNORECASE)


class _ParagraphDocument:
    """Pass one variant's paragraphs through the regular parser in-place."""
    def __init__(self, document, paragraphs):
        self._document = document
        self.paragraphs = paragraphs

    def add_table(self, rows=0, cols=0):
        return self._document.add_table(rows=rows, cols=cols)


def _combined_variant_header(text):
    match = VARIANT_HEADER_START.match(text.strip())
    if not match:
        return None
    tail = match.group(2).strip()
    if tail and tail[0] not in "-–—":
        return None
    number = int(match.group(1))
    id_match = VARIANT_ID.search(tail)
    student_id = int(id_match.group(1)) if id_match else None
    student_name = ""
    if id_match:
        student_name = re.sub(r"^\s*[-–—]\s*", "", tail[id_match.end():]).strip()
    elif tail:
        student_name = re.sub(r"^[-–—]\s*", "", tail).strip()
    return {"variant_number": number, "student_id_number": student_id,
            "student_full_name": student_name}


def _cell_match_fingerprint(cell):
    """Fingerprint displayed cell content while ignoring Word styling and labels."""
    parts = []
    ignored = {qn("w:pPr"), qn("w:rPr"), qn("w:tcPr"), qn("w:proofErr")}

    def add_related_image(node):
        rel_id = node.get(qn("r:embed")) or node.get(qn("r:id"))
        if not rel_id:
            return False
        try:
            blob = cell.part.related_parts[rel_id].blob
        except Exception:
            return False
        parts.append("IMG:" + hashlib.sha256(blob).hexdigest())
        return True

    def visit(node):
        if node.tag in ignored:
            return
        local = node.tag.rsplit("}", 1)[-1]
        if local in {"t"} and (node.tag.startswith("{" + qn("m:t").split("}")[0][1:]) or node.tag == qn("w:t")):
            parts.append(node.text or "")
            return
        if node.tag in {qn("w:tab"), qn("w:br"), qn("w:cr")}:
            parts.append(" ")
            return
        if local == "blip":
            if not add_related_image(node):
                parts.append("IMG:missing")
            return
        if local == "imagedata":
            if not add_related_image(node):
                parts.append("IMG:missing")
            return
        if node.tag.startswith("{" + qn("m:oMath").split("}")[0][1:]) and local not in {"oMath", "oMathPara"}:
            parts.append("<" + local + ">")
        for child in node:
            visit(child)

    visit(cell._tc)
    normalized = " ".join("".join(parts).split()).casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def link_question_groups(question_groups):
    """Give the same source ID and original option labels to matching questions."""
    if not question_groups or not question_groups[0]:
        raise ValueError("Moslashtirish uchun savollar topilmadi.")
    group_ids = []
    fingerprint_by_group = []
    for questions in question_groups:
        occurrences = {}
        fingerprints = {}
        ids = []
        for question in questions:
            option_fingerprints = [_cell_match_fingerprint(option["cell"]) for option in question["options"]]
            question_fingerprint = _cell_match_fingerprint(question["question_cell"])
            seed = question_fingerprint + ":" + ":".join(sorted(option_fingerprints))
            identity = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:24]
            occurrence = occurrences.get(identity, 0) + 1
            occurrences[identity] = occurrence
            source_id = f"restored-{identity}-{occurrence}"
            question["source_id"] = source_id
            ids.append(source_id)
            fingerprints[source_id] = option_fingerprints
        group_ids.append(set(ids))
        fingerprint_by_group.append(fingerprints)

    if any(ids != group_ids[0] for ids in group_ids[1:]):
        raise ValueError("Savollarni Word fayllari orasida ishonchli moslab bo‘lmadi.")

    canonical_options = {}
    for question in question_groups[0]:
        source_id = question["source_id"]
        mapping = canonical_options.setdefault(source_id, {})
        for option, fingerprint in zip(question["options"], fingerprint_by_group[0][source_id]):
            mapping.setdefault(fingerprint, []).append(option["original_label"])

    for group_index, questions in enumerate(question_groups):
        for question in questions:
            source_id = question["source_id"]
            available = canonical_options[source_id]
            used = {}
            option_fingerprints = fingerprint_by_group[group_index][source_id]
            for option, fingerprint in zip(question["options"], option_fingerprints):
                labels = available.get(fingerprint, [])
                offset = used.get(fingerprint, 0)
                if offset >= len(labels):
                    raise ValueError("Javob variantlarini Word fayllari orasida moslab bo‘lmadi.")
                option["original_label"] = labels[offset]
                used[fingerprint] = offset + 1
    return question_groups


def parse_combined_variants(file_path):
    """Read the generated all-variants question-only DOCX and preserve its order.

    The export puts each variant behind a heading such as
    ``Variant 3 - ID 0123 - Student Name``. Each group is parsed separately so
    question numbering may restart for every variant.
    """
    document = Document(file_path)
    if document.tables:
        raise ValueError("Umumiy Word faylida kutilmagan jadval bor; variantlarni ajratib bo‘lmadi.")
    groups = []
    current = None
    title = ""
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        header = _combined_variant_header(text)
        if header:
            if current is not None:
                groups.append(current)
            current = {**header, "paragraphs": []}
            continue
        if current is None:
            if text and not title:
                title = text
        else:
            # The combined exporter repeats the test title immediately before
            # each Variant heading; it is metadata, not part of the prior D option.
            if text and title and text == title:
                continue
            current["paragraphs"].append(paragraph)
    if current is not None:
        groups.append(current)
    if not title:
        title = "Tiklangan test"
    if not groups:
        raise ValueError(
            "Variant sarlavhalari topilmadi. ZIP ichidagi "
            "03_bitta_word/barcha_savollar_bitta_word.docx faylini yuklang."
        )
    numbers = [item["variant_number"] for item in groups]
    if len(numbers) != len(set(numbers)):
        raise ValueError("Umumiy Word faylida variant raqamlari takrorlangan.")
    if numbers != sorted(numbers):
        raise ValueError("Variantlar Word faylida raqamlar bo‘yicha tartib bilan joylashmagan.")
    restored = []
    question_counts = set()
    for group in groups:
        try:
            questions = parse_plain(_ParagraphDocument(document, group["paragraphs"]))
        except ValueError as error:
            raise ValueError(f"{group['variant_number']}-variantni o‘qib bo‘lmadi: {error}") from error
        if not questions:
            raise ValueError(f"{group['variant_number']}-variantda savollar topilmadi.")
        question_counts.add(len(questions))
        file_label = f"Variant {group['variant_number']:03d}"
        for index, question in enumerate(questions, start=1):
            question["source_number"] = str(index)
            question["source_file"] = file_label
            question["correct_original_label"] = ""
        restored.append({**group, "questions": questions})
    try:
        link_question_groups([group["questions"] for group in restored])
    except ValueError as error:
        raise ValueError(f"Variantlardagi savollarni boshqa variantlar bilan moslab bo‘lmadi: {error}") from error
    if len(question_counts) != 1:
        raise ValueError("Variantlarda savollar soni bir xil emas; OMR varaqasi tiklanmadi.")
    return title, restored

