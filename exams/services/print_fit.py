"""Overflow-only print layout fitting for saved Word variants."""
from io import BytesIO
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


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
    normal.font.size = Pt(12)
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
    cap = 24
    for run in doc.element.body.iter(qn('w:r')):
        props = run.find(qn('w:rPr'))
        if props is None:
            props = OxmlElement('w:rPr')
            run.insert(0, props)
        for tag in ('sz', 'szCs'):
            size = props.find(qn('w:' + tag))
            if size is None:
                size = OxmlElement('w:' + tag)
                props.append(size)
            old = size.get(qn('w:val'))
            size.set(qn('w:val'), str(min(int(old), cap) if old and old.isdigit() else cap))
    out = BytesIO()
    doc.save(out)
    return out.getvalue()
