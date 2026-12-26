"""Overflow-only print layout fitting for saved Word variants."""
import re
from io import BytesIO
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


CONTENT = ("t", "drawing", "object", "pict", "br", "sectPr", "sym", "tab", "fldSimple", "instrText")
BASE_PT = 12


def _is_empty(paragraph):
    """Bo'sh qator: na matn, na rasm, na formula."""
    if next(paragraph.iter(qn('m:oMath')), None) is not None:
        return False
    return not any(node.text and node.text.strip() if tag == "t" else True
                   for tag in CONTENT for node in paragraph.iter(qn('w:' + tag)))


def _squeeze_empty_paragraphs(doc):
    """Bo'sh qatorlar butun satr balandligini oladi: 30 savolda bu yarim betdan ko'p.
    Savollar orasida kichik oraliq qoladi, savol ichidagilari deyarli yo'qoladi."""
    for paragraph in doc.element.body.iter(qn('w:p')):
        if not _is_empty(paragraph):
            continue
        following = paragraph.getnext()
        between = (following is not None and following.tag == qn('w:p') and not _is_empty(following))
        spacing = paragraph.find(qn('w:pPr')).find(qn('w:spacing'))
        spacing.set(qn('w:line'), '120' if between else '20')
        spacing.set(qn('w:lineRule'), 'exact')


def _scale_pictures(doc, factor):
    """Rasm va formula rasmlarini matn bilan bir xil nisbatda kichraytiradi."""
    body = doc.element.body
    for node in body.iter():
        if node.tag in (qn('wp:extent'), qn('a:ext')):
            for attr in ('cx', 'cy'):
                if node.get(attr, '').isdigit():
                    node.set(attr, str(round(int(node.get(attr)) * factor)))
        elif node.get('style') and isinstance(node.tag, str) and node.tag.startswith('{urn:schemas-microsoft-com:vml}'):
            node.set('style', re.sub(
                r'(?<![\w-])(width|height):([\d.]+)(pt|in|cm|mm|px)',
                lambda m: f"{m[1]}:{float(m[2]) * factor:.2f}{m[3]}", node.get('style')))
    for position in body.iter(qn('w:position')):
        value = position.get(qn('w:val'), '')
        if re.fullmatch(r'-?\d+', value):
            position.set(qn('w:val'), str(round(int(value) * factor)))


def compact_question_docx(data, font_pt):
    """Make a print-only copy. Preserve equations, images and question order."""
    doc = Document(BytesIO(data))
    for section in doc.sections:
        section.top_margin = Cm(1.0)
        section.bottom_margin = Cm(1.0)
        section.left_margin = Cm(1.1)
        section.right_margin = Cm(1.1)
        cols = section._sectPr.find(qn('w:cols'))
        if cols is not None:
            cols.set(qn('w:space'), '480')
    normal = doc.styles['Normal']
    normal.font.size = Pt(font_pt)
    # Include paragraphs inside tables and text boxes.
    for p in doc.element.body.iter(qn('w:p')):
        props = p.find(qn('w:pPr'))
        if props is None:
            props = OxmlElement('w:pPr')
            p.insert(0, props)
        spacing = props.find(qn('w:spacing'))
        if spacing is None:
            spacing = OxmlElement('w:spacing')
            props.append(spacing)
        for attr in ('before', 'after'):
            spacing.set(qn('w:' + attr), '0')
        spacing.set(qn('w:line'), '240')
        spacing.set(qn('w:lineRule'), 'auto')
        for tag in ('keepNext', 'pageBreakBefore'):
            el = props.find(qn('w:' + tag))
            if el is not None:
                props.remove(el)
    # Limit explicit sizes while keeping smaller scripts and existing emphasis.
    cap = round(font_pt * 2)
    runs = [*doc.element.body.iter(qn('w:r')), *doc.element.body.iter(qn('m:r'))]
    for run in runs:
        props = run.find(qn('w:rPr'))
        if props is None:
            props = OxmlElement('w:rPr')
            # Formula ichida m:rPr birinchi turishi shart.
            run.insert(1 if run.find(qn('m:rPr')) is not None else 0, props)
        for tag in ('sz', 'szCs'):
            size = props.find(qn('w:' + tag))
            if size is None:
                size = OxmlElement('w:' + tag)
                props.append(size)
            old = size.get(qn('w:val'))
            size.set(qn('w:val'), str(min(int(old), cap) if old and old.isdigit() else cap))
    _squeeze_empty_paragraphs(doc)
    if font_pt < BASE_PT:
        _scale_pictures(doc, font_pt / BASE_PT)
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
