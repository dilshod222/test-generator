"""Javoblarni kengligiga qarab sahifaga joylash."""
from copy import deepcopy
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import re

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Pt
from docx.text.paragraph import Paragraph
from PIL import ImageFont

PRINT_FONT_PT = 12


@lru_cache(maxsize=1)
def print_font():
    for path in (Path("C:/Windows/Fonts/cambria.ttc"), Path("C:/Windows/Fonts/arial.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")):
        if path.exists():
            return ImageFont.truetype(str(path), PRINT_FONT_PT * 4)
    return ImageFont.load_default()


def text_width(text):
    return print_font().getlength(text) / 4


def math_width(node):
    if node.tag in (qn("m:t"), qn("w:t")):
        return text_width(node.text or "")
    if node.tag.endswith("Pr"):
        return 0
    if node.tag == qn("m:oMath"):
        # Word tenglama shriftida operatorlar orasidagi masofa kattaroq bo‘lishi mumkin.
        return sum(math_width(c) for c in node) * 1.08
    if node.tag == qn("m:d"):
        props = node.find(qn("m:dPr"))
        def delimiter(tag, default):
            el = props.find(qn("m:" + tag)) if props is not None else None
            return el.get(qn("m:val"), default) if el is not None else default
        left, right = delimiter("begChr", "("), delimiter("endChr", ")")
        return sum(math_width(c) for c in node if c.tag == qn("m:e")) + text_width(left + right) + 1
    if node.tag == qn("m:f"):
        return max((math_width(c) for c in node), default=0) + 3
    if node.tag in (qn("m:sSup"), qn("m:sSub"), qn("m:sSubSup")):
        base = node.find(qn("m:e"))
        return (math_width(base) if base is not None else 0) + sum(
            math_width(c) * .72 for c in node if c is not base and not c.tag.endswith("Pr"))
    if node.tag == qn("w:drawing"):
        extent = next(node.iter(qn("wp:extent")), None)
        return int(extent.get("cx", "0")) / 12700 if extent is not None else 0
    return sum(math_width(c) for c in node)


def choice_width_points(cell, label):
    paragraphs = cell._tc.findall(qn("w:p"))
    width = max((math_width(p) for p in paragraphs), default=0)
    return width + (text_width(label + ") ") if label else 0)


def choose_columns(widths, column_points):
    # Har bir katakda kichik chekinish va Word shrift farqi uchun joy.
    for count in (4, 2):
        if max(widths, default=0) + 6 <= column_points / count:
            return count
    return 1


def choice_columns(options, column_points):
    return choose_columns([choice_width_points(o["cell"], o["new_label"]) for o in options],
                          column_points)


def _label(paragraph):
    text = "".join(paragraph.xpath(".//w:t/text()"))
    match = re.match(r"^\s*([ABCD])\)", text)
    return match.group(1) if match else None


def _place_choices(document, anchor, groups, column_points):
    widths = [max((math_width(p) for p in group), default=0) for group in groups]
    count = choose_columns(widths, column_points)
    if count == 1:
        for group in groups:
            for block in group:
                copy = deepcopy(block)
                anchor.addprevious(copy)
                fmt = Paragraph(copy, document).paragraph_format
                fmt.keep_together = True
                fmt.space_before = Pt(0)
                fmt.space_after = Pt(1)
    else:
        table = document.add_table(rows=(4 + count - 1) // count, cols=count)
        table.autofit = False
        width = Emu(round(column_points * 12700 / count))
        for col in table.columns:
            col.width = width
        borders = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            item = OxmlElement("w:" + side)
            item.set(qn("w:val"), "nil")
            borders.append(item)
        table._tbl.tblPr.append(borders)
        margins = OxmlElement("w:tblCellMar")
        for side, value in (("top", "0"), ("bottom", "0"), ("left", "0"), ("right", "60")):
            item = OxmlElement("w:" + side)
            item.set(qn("w:w"), value)
            item.set(qn("w:type"), "dxa")
            margins.append(item)
        table._tbl.tblPr.append(margins)
        for i, cell in enumerate(c for row in table.rows for c in row.cells):
            cell.width = width
            if i >= len(groups):
                continue
            for p in list(cell._tc.findall(qn("w:p"))):
                cell._tc.remove(p)
            for block in groups[i]:
                copy = deepcopy(block)
                cell._tc.append(copy)
                fmt = Paragraph(copy, cell).paragraph_format
                fmt.keep_together = True
                fmt.space_before = Pt(0)
                fmt.space_after = Pt(0)
        anchor.addprevious(table._tbl)
    anchor.getparent().remove(anchor)


def normalize_question_fonts(document):
    """Savol va javob matnlarini barcha saqlangan variantlarda bir xil qiladi."""
    active = not any(p.find(".//" + qn("w:sectPr")) is not None
                     for p in document.element.body.findall(qn("w:p")))
    changed = False
    for block in document.element.body:
        if block.tag == qn("w:p") and block.find(".//" + qn("w:sectPr")) is not None:
            active = not active
            continue
        if not active or block.tag == qn("w:sectPr"):
            continue
        for run in block.iter(qn("w:r")):
            props = run.find(qn("w:rPr"))
            if props is None:
                props = OxmlElement("w:rPr")
                run.insert(0, props)
            fonts = props.find(qn("w:rFonts"))
            if fonts is None:
                fonts = OxmlElement("w:rFonts")
                props.insert(0, fonts)
            for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme", "csTheme"):
                fonts.attrib.pop(qn("w:" + attr), None)
            for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
                fonts.set(qn("w:" + attr), "Cambria Math")
            for tag in ("sz", "szCs"):
                size = props.find(qn("w:" + tag))
                if size is None:
                    size = OxmlElement("w:" + tag)
                    props.append(size)
                size.set(qn("w:val"), str(PRINT_FONT_PT * 2))
            changed = True
    return changed


def reflow_wide_answer_tables(docx_bytes):
    """Saqlangan jadvallar va alohida javob qatorlarini qayta joylaydi."""
    document = Document(BytesIO(docx_bytes))
    section = next((s for s in document.sections if (s._sectPr.find(qn("w:cols")) is not None and int(s._sectPr.find(qn("w:cols")).get(qn("w:num"), "1")) == 2)), document.sections[0])
    cols = section._sectPr.find(qn("w:cols"))
    n = int(cols.get(qn("w:num"), "1")) if cols is not None else 1
    gap = int(cols.get(qn("w:space"), "720")) * 635 if cols is not None else 0
    column_points = (section.page_width - section.left_margin - section.right_margin - gap * (n - 1)) / n / 12700
    changed = normalize_question_fonts(document)
    for table in list(document.tables):
        cells = [c for row in table.rows for c in row.cells]
        if any(c._tc.find(qn("w:tbl")) is not None for c in cells):
            continue
        groups = [list(c._tc.findall(qn("w:p"))) for c in cells]
        if any((not g or not _label(g[0])) and
               c._tc.xpath(".//w:t[normalize-space()] | .//m:oMath | .//w:drawing | .//w:object")
               for c, g in zip(cells, groups)):
            continue
        groups = [g for g in groups if g and _label(g[0])]
        if len(groups) != 4 or [_label(g[0]) for g in groups] != list("ABCD"):
            continue
        _place_choices(document, table._tbl, groups, column_points)
        changed = True
    body = document.element.body
    children = list(body)
    i = 0
    while i + 3 < len(children):
        blocks = children[i:i + 4]
        if (all(b.tag == qn("w:p") for b in blocks)
                and [_label(b) for b in blocks] == list("ABCD")
                and all(b.getparent() is body for b in blocks)
                and not any(b.xpath(".//w:sectPr | .//w:br[@w:type='page']") for b in blocks)):
            # Vaqtinchalik tayanch eski paragraflarning o'rnini saqlaydi.
            anchor = OxmlElement("w:p")
            blocks[0].addprevious(anchor)
            _place_choices(document, anchor, [[b] for b in blocks], column_points)
            for b in blocks:
                body.remove(b)
            changed = True
            i += 4
        else:
            i += 1
    if not changed:
        return docx_bytes
    out = BytesIO()
    document.save(out)
    return out.getvalue()
