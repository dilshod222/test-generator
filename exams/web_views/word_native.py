import random
import re
import base64
import zipfile
import os
import posixpath
import xml.etree.ElementTree as ET

from collections import defaultdict
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace

from django.contrib import messages
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.shortcuts import get_object_or_404, redirect, render

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION, WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from exams.models import (
    WordNativeTest,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)
from exams.web_views.word_native_forms import (
    WordNativeImportForm,
    WordNativeTestEditForm,
    WordNativeScanUploadForm,
)
from exams.services.answer_policy import normalize_key, answer_is_correct, key_label, compact_key, FULL_CREDIT_NOTE
from exams.services.download_names import native_test_download_name
from exams.services.word_answer_keys import prepare_questions, test_key_ready, PENDING_MESSAGE
from exams.services.word_native_omr import process_answer_sheet_image_bytes
from exams.services.print_layout import PRINT_FONT_PT, choice_columns

from exams.views import build_answer_sheet_image, build_answer_sheet_pdf


ANSWER_LABELS = ["A", "B", "C", "D"]

OUTPUT_FONT_NAME = "Cambria Math"
OUTPUT_FONT_SIZE_PT = 14

# 60-100 ta variant yaratishda DOCX generation parallel bajariladi.
VARIANT_BUILD_WORKERS = min(4, max(1, (os.cpu_count() or 2)))

RED = (220, 35, 35)
DARK_BLUE = (25, 35, 120)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)

DOCX_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOCX_IMAGE_REL_SUFFIX = "/image"
DOCX_WORD_RELS_PREFIX = "word/_rels/"
DOCX_RELS_EXT = ".rels"
DOCX_MEDIA_PREFIX = "word/media/"

ET.register_namespace("", DOCX_REL_NS)


# ============================================================
# GENERAL HELPERS
# ============================================================

def normalize_correct_answer(value):
    if not value:
        return ""

    value = value.strip().upper()
    value = value.replace(")", "").replace(".", "").strip()

    mapping = {
        "A": "A",
        "А": "A",
        "B": "B",
        "Б": "B",
        "C": "C",
        "С": "C",
        "D": "D",
        "Д": "D",
    }

    return mapping.get(value, "")


def clean_text(value):
    if not value:
        return ""

    return " ".join(value.replace("\n", " ").split()).strip()

def _local_xml_name(tag):
    return str(tag or "").split("}", 1)[-1]


def get_cell_text_for_online(cell):
    """
    Word jadval cell ichidagi matnni to'liqroq olishga harakat qiladi.

    Oddiy cell.text ayrim Equation/OMML matnlarini tushirib qoldirishi mumkin.
    Shuning uchun w:t bilan birga math m:t text node'lari ham yig'iladi.
    """

    if cell is None:
        return ""

    parts = []

    try:
        for paragraph in cell.paragraphs:
            paragraph_parts = []

            for node in paragraph._element.iter():
                local_name = _local_xml_name(node.tag)

                if local_name in ["t", "instrText"] and node.text:
                    paragraph_parts.append(node.text)
                elif local_name in ["tab"]:
                    paragraph_parts.append(" ")
                elif local_name in ["br", "cr"]:
                    paragraph_parts.append(" ")

            paragraph_text = "".join(paragraph_parts).strip()
            if paragraph_text:
                parts.append(paragraph_text)
    except Exception:
        pass

    text = " ".join(parts).strip()

    if not text:
        text = getattr(cell, "text", "") or ""

    return clean_text(text)

def get_cell_images_for_online(cell):
    """
    Word cell ichidagi rasmlarni data URL ko'rinishida qaytaradi.
    Shunda online test offline desktop EXE ichida ham alohida media endpoint talab qilmaydi.
    """

    images = []

    try:
        xml_elements = list(cell._tc.iter())
    except Exception:
        xml_elements = []

    blips = [
        element
        for element in xml_elements
        if str(getattr(element, "tag", "")).endswith("}blip")
    ]

    seen_relation_ids = set()

    for blip in blips:
        relation_id = (
            blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            or blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}link")
        )

        if not relation_id or relation_id in seen_relation_ids:
            continue

        seen_relation_ids.add(relation_id)

        try:
            image_part = cell.part.related_parts[relation_id]
            content_type = getattr(image_part, "content_type", "image/png") or "image/png"
            blob = image_part.blob
        except Exception:
            continue

        if not blob:
            continue

        encoded = base64.b64encode(blob).decode("ascii")

        images.append({
            "data_url": f"data:{content_type};base64,{encoded}",
            "content_type": content_type,
        })

    return images


def build_online_cell_content(cell):
    return {
        "text": get_cell_text_for_online(cell),
        "images": get_cell_images_for_online(cell),
    }








def get_cell_images_for_online(cell):
    """
    Word cell ichidagi rasmlarni data URL ko'rinishida qaytaradi.
    Shunda online test offline desktop EXE ichida ham alohida media endpoint talab qilmaydi.
    """

    images = []

    try:
        xml_elements = list(cell._tc.iter())
    except Exception:
        xml_elements = []

    blips = [
        element
        for element in xml_elements
        if str(getattr(element, "tag", "")).endswith("}blip")
    ]

    seen_relation_ids = set()

    for blip in blips:
        relation_id = (
            blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            or blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}link")
        )

        if not relation_id or relation_id in seen_relation_ids:
            continue

        seen_relation_ids.add(relation_id)

        try:
            image_part = cell.part.related_parts[relation_id]
            content_type = getattr(image_part, "content_type", "image/png") or "image/png"
            blob = image_part.blob
        except Exception:
            continue

        if not blob:
            continue

        encoded = base64.b64encode(blob).decode("ascii")

        images.append({
            "data_url": f"data:{content_type};base64,{encoded}",
            "content_type": content_type,
        })

    return images


def build_online_cell_content(cell):
    return {
        "text": get_cell_text_for_online(cell),
        "images": get_cell_images_for_online(cell),
    }


def get_font(size=18, bold=False):
    """
    Serverda font bo‘lmasa ham yiqilmasligi uchun fallback bor.
    """

    font_candidates = []

    if bold:
        font_candidates.extend([
            "arialbd.ttf",
            "Arial Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ])
    else:
        font_candidates.extend([
            "arial.ttf",
            "Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ])

    for font_path in font_candidates:
        try:
            return ImageFont.truetype(font_path, size)
        except Exception:
            continue

    return ImageFont.load_default()


def draw_centered_text(draw, box, text, font, fill=RED):
    x1, y1, x2, y2 = box

    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
    except Exception:
        text_width, text_height = draw.textsize(text, font=font)

    x = x1 + ((x2 - x1) - text_width) / 2
    y = y1 + ((y2 - y1) - text_height) / 2 - 1

    draw.text((x, y), text, font=font, fill=fill)


# ============================================================
# DOCX MEDIA SAFETY HELPERS
# ============================================================


def _is_word_rels_path(path):
    return path.startswith(DOCX_WORD_RELS_PREFIX) and path.endswith(DOCX_RELS_EXT)


def _source_part_from_rels_path(rels_path):
    filename = rels_path[len(DOCX_WORD_RELS_PREFIX):-len(DOCX_RELS_EXT)]
    return "word/" + filename


def _normalize_docx_archive_target(source_base_dir, target):
    if not target:
        return None

    if target.startswith("/"):
        normalized = target.lstrip("/")
    else:
        normalized = posixpath.normpath(posixpath.join(source_base_dir, target))

    if normalized.startswith("../"):
        return None

    return normalized


def _target_from_archive_path(source_base_dir, archive_path):
    return posixpath.relpath(archive_path, source_base_dir)


def _unique_media_archive_path(original_archive_path, rel_id, used_names):
    folder = posixpath.dirname(original_archive_path)
    base_name = posixpath.basename(original_archive_path)
    stem, extension = os.path.splitext(base_name)

    safe_rel_id = "".join(
        char if char.isalnum() or char in ("_", "-") else "_"
        for char in str(rel_id or "image")
    )

    candidate = posixpath.join(folder, f"{stem}_{safe_rel_id}{extension}")
    counter = 2

    while candidate in used_names:
        candidate = posixpath.join(folder, f"{stem}_{safe_rel_id}_{counter}{extension}")
        counter += 1

    used_names.add(candidate)
    return candidate


def _copy_zip_info(source_info, new_filename):
    target_info = zipfile.ZipInfo(new_filename, source_info.date_time)
    target_info.compress_type = zipfile.ZIP_DEFLATED
    target_info.comment = source_info.comment
    target_info.extra = source_info.extra
    target_info.internal_attr = source_info.internal_attr
    target_info.external_attr = source_info.external_attr
    target_info.create_system = source_info.create_system
    return target_info


def _collect_docx_image_relationship_refs(zip_file):
    rel_trees = {}
    refs_by_archive_target = defaultdict(list)

    for info in zip_file.infolist():
        rels_path = info.filename

        if not _is_word_rels_path(rels_path):
            continue

        try:
            tree = ET.ElementTree(ET.fromstring(zip_file.read(info)))
        except Exception:
            continue

        source_part = _source_part_from_rels_path(rels_path)
        source_base_dir = posixpath.dirname(source_part)
        root = tree.getroot()
        has_image_rel = False

        for rel_element in root.findall(f"{{{DOCX_REL_NS}}}Relationship"):
            rel_type = rel_element.attrib.get("Type", "")
            target_mode = rel_element.attrib.get("TargetMode", "")

            if target_mode == "External":
                continue

            if not rel_type.endswith(DOCX_IMAGE_REL_SUFFIX):
                continue

            target = rel_element.attrib.get("Target", "")
            archive_target = _normalize_docx_archive_target(
                source_base_dir=source_base_dir,
                target=target,
            )

            if not archive_target:
                continue

            if not archive_target.startswith(DOCX_MEDIA_PREFIX):
                continue

            refs_by_archive_target[archive_target].append({
                "rels_path": rels_path,
                "rel_element": rel_element,
                "source_base_dir": source_base_dir,
                "archive_target": archive_target,
            })
            has_image_rel = True

        if has_image_rel:
            rel_trees[rels_path] = tree

    return rel_trees, refs_by_archive_target


def repair_docx_duplicate_media_bytes(docx_bytes):
    """
    python-docx source DOCX ichidagi rasmni deepcopy qilib, keyin yangi answer-sheet
    rasmini qo'shganda ba'zan ZIP ichida bir xil word/media/image1.png ikki marta
    yozilib qoladi. Word oxirgi relationshipni noto'g'ri image1.png bilan ochadi.

    Bu helper DOCX save qilingandan keyin duplicate media nomlarini ajratadi va
    .rels Target qiymatlarini mos yangi nomlarga buradi. Savol/OMR logicga tegmaydi.
    """

    with zipfile.ZipFile(BytesIO(docx_bytes), "r") as zin:
        infos = zin.infolist()

        entries_by_name = defaultdict(list)
        for info in infos:
            entries_by_name[info.filename].append(info)

        has_duplicate = any(len(items) > 1 for items in entries_by_name.values())

        if not has_duplicate:
            return docx_bytes

        rel_trees, refs_by_archive_target = _collect_docx_image_relationship_refs(zin)
        used_names = {info.filename for info in infos}
        occurrence_new_names = {}

        for archive_path, duplicate_entries in entries_by_name.items():
            if len(duplicate_entries) <= 1:
                continue

            refs = refs_by_archive_target.get(archive_path, [])

            if archive_path.startswith(DOCX_MEDIA_PREFIX) and len(refs) > 1:
                for index, _entry in enumerate(duplicate_entries):
                    if index < len(refs):
                        ref = refs[index]

                        if index == 0:
                            new_archive_path = archive_path
                        else:
                            rel_id = ref["rel_element"].attrib.get("Id", f"dup{index + 1}")
                            new_archive_path = _unique_media_archive_path(
                                original_archive_path=archive_path,
                                rel_id=rel_id,
                                used_names=used_names,
                            )
                            ref["rel_element"].set(
                                "Target",
                                _target_from_archive_path(
                                    source_base_dir=ref["source_base_dir"],
                                    archive_path=new_archive_path,
                                ),
                            )

                        occurrence_new_names[(archive_path, index)] = new_archive_path
                    else:
                        occurrence_new_names[(archive_path, index)] = None

            elif archive_path.startswith(DOCX_MEDIA_PREFIX) and len(refs) == 1:
                for index, _entry in enumerate(duplicate_entries):
                    occurrence_new_names[(archive_path, index)] = (
                        archive_path if index == len(duplicate_entries) - 1 else None
                    )

            else:
                for index, _entry in enumerate(duplicate_entries):
                    occurrence_new_names[(archive_path, index)] = (
                        archive_path if index == 0 else None
                    )

        output = BytesIO()
        occurrence_counter = defaultdict(int)
        written_names = set()

        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in infos:
                archive_path = info.filename
                occurrence_index = occurrence_counter[archive_path]
                occurrence_counter[archive_path] += 1

                if archive_path in rel_trees:
                    if archive_path in written_names:
                        continue

                    rel_xml = ET.tostring(
                        rel_trees[archive_path].getroot(),
                        encoding="UTF-8",
                        xml_declaration=True,
                    )
                    zout.writestr(_copy_zip_info(info, archive_path), rel_xml)
                    written_names.add(archive_path)
                    continue

                new_archive_path = occurrence_new_names.get(
                    (archive_path, occurrence_index),
                    archive_path,
                )

                if new_archive_path is None:
                    continue

                if new_archive_path in written_names:
                    continue

                zout.writestr(
                    _copy_zip_info(info, new_archive_path),
                    zin.read(info),
                )
                written_names.add(new_archive_path)

        output.seek(0)
        return output.getvalue()


# ============================================================
# DOCX XML HELPERS
# ============================================================

def set_section_columns(section, column_count=1, space_twips="720"):
    sect_pr = section._sectPr

    cols = sect_pr.xpath("./w:cols")
    if cols:
        cols_element = cols[0]
    else:
        cols_element = OxmlElement("w:cols")
        sect_pr.append(cols_element)

    cols_element.set(qn("w:num"), str(column_count))
    cols_element.set(qn("w:space"), str(space_twips))


def set_table_borders(table, color="C33", size="8"):
    tbl = table._tbl
    tbl_pr = tbl.tblPr

    borders = tbl_pr.first_child_found_in("w:tblBorders")

    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)

    for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        tag = "w:" + edge
        element = borders.find(qn(tag))

        if element is None:
            element = OxmlElement(tag)
            borders.append(element)

        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def get_or_create_run_properties(run_element):
    r_pr = run_element.find(qn("w:rPr"))

    if r_pr is None:
        r_pr = OxmlElement("w:rPr")
        run_element.insert(0, r_pr)

    return r_pr


def force_run_style_in_xml(
    xml_element,
    font_name=OUTPUT_FONT_NAME,
    font_size_pt=OUTPUT_FONT_SIZE_PT,
):
    size_half_points = str(int(font_size_pt * 2))

    for run_element in xml_element.iter(qn("w:r")):
        r_pr = get_or_create_run_properties(run_element)

        r_fonts = r_pr.find(qn("w:rFonts"))

        if r_fonts is None:
            r_fonts = OxmlElement("w:rFonts")
            r_pr.append(r_fonts)

        r_fonts.set(qn("w:ascii"), font_name)
        r_fonts.set(qn("w:hAnsi"), font_name)
        r_fonts.set(qn("w:eastAsia"), font_name)
        r_fonts.set(qn("w:cs"), font_name)

        sz = r_pr.find(qn("w:sz"))

        if sz is None:
            sz = OxmlElement("w:sz")
            r_pr.append(sz)

        sz.set(qn("w:val"), size_half_points)

        sz_cs = r_pr.find(qn("w:szCs"))

        if sz_cs is None:
            sz_cs = OxmlElement("w:szCs")
            r_pr.append(sz_cs)

        sz_cs.set(qn("w:val"), size_half_points)


def normalize_paragraph_style(paragraph, left_indent_cm=0, space_after_pt=1, font_size=OUTPUT_FONT_SIZE_PT):
    paragraph.paragraph_format.left_indent = Cm(left_indent_cm)
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(space_after_pt)
    paragraph.paragraph_format.line_spacing = 1.0

    for run in paragraph.runs:
        run.font.name = OUTPUT_FONT_NAME
        run.font.size = Pt(font_size)


def copy_related_media_relationships(source_part, target_part, copied_element):
    relationship_attrs = [
        qn("r:embed"),
        qn("r:link"),
        qn("r:id"),
    ]

    for element in copied_element.iter():
        for attr_name in relationship_attrs:
            old_r_id = element.get(attr_name)

            if not old_r_id:
                continue

            if old_r_id not in source_part.rels:
                continue

            rel = source_part.rels[old_r_id]

            try:
                if rel.is_external:
                    new_r_id = target_part.relate_to(
                        rel.target_ref,
                        rel.reltype,
                        is_external=True,
                    )
                else:
                    new_r_id = target_part.relate_to(
                        rel.target_part,
                        rel.reltype,
                    )

                element.set(attr_name, new_r_id)

            except Exception:
                continue


def fit_copied_drawings_to_column(element, document):
    """Keep pictures inside the printable column and in the text flow."""
    section = document.sections[-1]
    cols = section._sectPr.find(qn("w:cols"))
    count = max(1, int(cols.get(qn("w:num"), "1"))) if cols is not None else 1
    gap = int(cols.get(qn("w:space"), "720")) * 635 if cols is not None else 0
    available = int((section.page_width - section.left_margin - section.right_margin
                     - gap * (count - 1)) / count) - int(Cm(0.15))
    for drawing in element.iter(qn("w:drawing")):
        for anchor in list(drawing.iter(qn("wp:anchor"))):
            # Floating page coordinates do not survive a change to columns.
            inline = OxmlElement("wp:inline")
            for attr in ("distT", "distB", "distL", "distR"):
                inline.set(attr, "0")
            for tag in ("wp:extent", "wp:effectExtent", "wp:docPr",
                        "wp:cNvGraphicFramePr", "a:graphic"):
                child = anchor.find(qn(tag))
                if child is not None:
                    inline.append(deepcopy(child))
            if inline.find(qn("wp:extent")) is not None:
                drawing.replace(anchor, inline)
        for inline in drawing.iter(qn("wp:inline")):
            extent = inline.find(qn("wp:extent"))
            if extent is None:
                continue
            width, height = int(extent.get("cx", "0")), int(extent.get("cy", "0"))
            if width <= 0 or height <= 0 or width <= available:
                continue
            ratio = available / width
            extent.set("cx", str(available))
            extent.set("cy", str(round(height * ratio)))
            # Picture transform must agree with the Word drawing extent.
            for shape in inline.iter(qn("pic:spPr")):
                transform = shape.find(qn("a:xfrm"))
                size = transform.find(qn("a:ext")) if transform is not None else None
                if size is not None:
                    size.set("cx", str(available))
                    size.set("cy", str(round(height * ratio)))


def append_source_paragraph_to_target(source_paragraph, target_paragraph):
    copied = False

    source_part = source_paragraph.part
    target_part = target_paragraph.part

    for child in source_paragraph._p:
        if child.tag == qn("w:pPr"):
            continue

        copied_child = deepcopy(child)

        copy_related_media_relationships(
            source_part=source_part,
            target_part=target_part,
            copied_element=copied_child,
        )

        fit_copied_drawings_to_column(copied_child, target_paragraph.part.document)
        force_run_style_in_xml(copied_child)

        target_paragraph._p.append(copied_child)
        copied = True

    return copied


def copy_cell_content_as_paragraphs(
    document,
    source_cell,
    prefix_text=None,
    prefix_bold=True,
    left_indent_cm=0,
    font_size=OUTPUT_FONT_SIZE_PT,
    space_after_pt=1,
):
    from docx.text.paragraph import Paragraph

    # Savol kataklarida rasm/chizmalar ba'zan ichki Word jadvali sifatida
    # saqlanadi. Faqat cell.paragraphs ni ko'chirish bunday chizmalarni tashlab
    # ketadi, shu sababli paragraf va jadval bloklarini asl tartibida ko'chiramiz.
    source_blocks = [
        child for child in source_cell._tc
        if child.tag in {qn("w:p"), qn("w:tbl")}
    ]

    if not source_blocks:
        paragraph = document.add_paragraph()
        normalize_paragraph_style(
            paragraph=paragraph,
            left_indent_cm=left_indent_cm,
            space_after_pt=space_after_pt,
            font_size=font_size,
        )
        if prefix_text:
            run = paragraph.add_run(prefix_text)
            run.bold = prefix_bold
            run.font.name = OUTPUT_FONT_NAME
            run.font.size = Pt(font_size)
        return

    prefix_pending = bool(prefix_text)
    for source_block in source_blocks:
        if source_block.tag == qn("w:tbl"):
            copied_table = deepcopy(source_block)
            copy_related_media_relationships(
                source_part=source_cell.part,
                target_part=document.part,
                copied_element=copied_table,
            )
            fit_copied_drawings_to_column(copied_table, document)
            placeholder = document.add_table(rows=1, cols=1)
            placeholder._tbl.getparent().replace(placeholder._tbl, copied_table)
            continue

        source_paragraph = Paragraph(source_block, source_cell)
        paragraph = document.add_paragraph()
        normalize_paragraph_style(
            paragraph=paragraph,
            left_indent_cm=left_indent_cm,
            space_after_pt=space_after_pt,
            font_size=font_size,
        )

        if prefix_pending:
            run = paragraph.add_run(prefix_text)
            run.bold = prefix_bold
            run.font.name = OUTPUT_FONT_NAME
            run.font.size = Pt(font_size)
            prefix_pending = False

        copied = append_source_paragraph_to_target(
            source_paragraph=source_paragraph,
            target_paragraph=paragraph,
        )
        if not copied and source_paragraph.text:
            run = paragraph.add_run(source_paragraph.text)
            run.font.name = OUTPUT_FONT_NAME
            run.font.size = Pt(font_size)

        normalize_paragraph_style(
            paragraph=paragraph,
            left_indent_cm=left_indent_cm,
            space_after_pt=space_after_pt,
            font_size=font_size,
        )


# ============================================================
# WORD TABLE PARSER
# ============================================================

def parse_native_questions_from_docx(file_path):
    if str(file_path).lower().endswith(".pdf"):
        from exams.services.pdf_question_parser import parse_questions_from_pdf
        return parse_questions_from_pdf(file_path)
    from exams.services.word_question_parser import parse_questions
    return parse_questions(file_path)


# ============================================================
# DOCX GENERATOR
# ============================================================

def configure_document(document):
    section = document.sections[0]

    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)

    set_section_columns(section, 1)

    for style_name in ["Normal", "Body Text"]:
        try:
            style = document.styles[style_name]
            style.font.name = OUTPUT_FONT_NAME
            style.font.size = Pt(OUTPUT_FONT_SIZE_PT)
        except Exception:
            continue


def printable_test_title(title, fallback="Test savollari"):
    title = str(title or "").strip()
    title = re.sub(r"(?<!\w)\d+\s*[-–]?\s*monitoring\b", " ", title, flags=re.IGNORECASE)
    title = re.sub(r"\s+", " ", title).strip(" -–")
    return title or fallback


def native_test_paper_title(native_test):
    fallback = getattr(native_test, "get_subject_display", lambda: "Test savollari")()
    return printable_test_title(getattr(native_test, "title", ""), fallback=fallback)


def add_title(document, title, variant_number, variant_label=None):
    title_paragraph = document.add_paragraph()
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_paragraph.paragraph_format.space_before = Pt(2)
    title_paragraph.paragraph_format.space_after = Pt(7)
    title_paragraph.paragraph_format.keep_with_next = True

    title_run = title_paragraph.add_run(printable_test_title(title))
    title_run.bold = True
    title_run.font.name = OUTPUT_FONT_NAME
    title_run.font.size = Pt(18)
    title_run.font.color.rgb = RGBColor(31, 57, 91)

    paragraph_properties = title_paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "10")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), "4A78A8")
    borders.append(bottom)
    paragraph_properties.append(borders)

    variant_paragraph = document.add_paragraph()
    variant_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    variant_paragraph.paragraph_format.space_after = Pt(12)
    variant_paragraph.paragraph_format.keep_with_next = True
    variant_properties = variant_paragraph._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), "EAF1F8")
    variant_properties.append(shading)

    variant_run = variant_paragraph.add_run(variant_label or f"Variant {variant_number}")
    variant_run.bold = True
    variant_run.font.name = OUTPUT_FONT_NAME
    variant_run.font.size = Pt(OUTPUT_FONT_SIZE_PT)
    variant_run.font.color.rgb = RGBColor(44, 91, 138)


def start_two_column_questions_section(document):
    section = document.add_section(WD_SECTION.CONTINUOUS)

    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)

    set_section_columns(section, 2, space_twips="720")


def add_native_question(document, question_number, question_cell, option_items):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.shared import Emu

    copy_cell_content_as_paragraphs(
        document=document,
        source_cell=question_cell,
        prefix_text=f"{question_number}. ",
        prefix_bold=True,
        left_indent_cm=0,
        font_size=PRINT_FONT_PT,
        space_after_pt=2,
    )

    section = document.sections[-1]
    cols = section._sectPr.find(qn("w:cols"))
    gap = int(cols.get(qn("w:space"), "720")) * 635 if cols is not None else 0
    column_width = int((section.page_width - section.left_margin - section.right_margin - gap) / 2)
    count = choice_columns(option_items, column_width / 12700)
    # Nested layout tables are copied as full blocks.
    if any(any(c.tag == qn("w:tbl") for c in o["cell"]._tc) for o in option_items):
        count = 1
    if count == 1:
        for item in option_items:
            copy_cell_content_as_paragraphs(
                document=document, source_cell=item["cell"],
                prefix_text=f'{item["new_label"]}) ', prefix_bold=False,
                font_size=PRINT_FONT_PT, space_after_pt=1,
            )
    else:
        table = document.add_table(rows=(len(option_items) + count - 1) // count, cols=count)
        table.autofit = False
        table.alignment = WD_TABLE_ALIGNMENT.LEFT
        cell_width = Emu(column_width // count)
        for col in table.columns:
            col.width = cell_width
        borders = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            border = OxmlElement("w:" + side)
            border.set(qn("w:val"), "nil")
            borders.append(border)
        table._tbl.tblPr.append(borders)
        margins = OxmlElement("w:tblCellMar")
        for side, value in (("top", "0"), ("bottom", "0"), ("left", "0"), ("right", "60")):
            margin = OxmlElement("w:" + side)
            margin.set(qn("w:w"), value)
            margin.set(qn("w:type"), "dxa")
            margins.append(margin)
        table._tbl.tblPr.append(margins)
        for row_index, row in enumerate(table.rows):
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for col_index, cell in enumerate(row.cells):
                cell.width = cell_width
                index = row_index * count + col_index
                if index >= len(option_items):
                    continue
                item = option_items[index]
                # Remove the empty initial paragraph before copying the choice.
                cell._tc.remove(cell.paragraphs[0]._p)
                copy_cell_content_as_paragraphs(
                    document=cell, source_cell=item["cell"],
                    prefix_text=f'{item["new_label"]}) ', prefix_bold=False,
                    font_size=PRINT_FONT_PT, space_after_pt=0,
                )
                for paragraph in cell.paragraphs:
                    paragraph.paragraph_format.keep_together = True

    spacer = document.add_paragraph()

    normalize_paragraph_style(
        paragraph=spacer,
        left_indent_cm=0,
        space_after_pt=2,
    )


# ============================================================
# ANSWER SHEET IMAGE GENERATOR
# Variant raqami aynan shu yerda chizilayotgan paytda bo‘yaladi.
# ============================================================

def pt_to_px(x_pt, y_pt, x0, y0, scale):
    return (
        int(x0 + x_pt * scale),
        int(y0 + y_pt * scale),
    )


def draw_circle_with_text(draw, cx, cy, radius, text, font, outline=RED, fill_text=RED, width=2):
    draw.ellipse(
        [
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
        ],
        outline=outline,
        width=width,
    )

    draw_centered_text(
        draw=draw,
        box=[
            cx - radius,
            cy - radius,
            cx + radius,
            cy + radius,
        ],
        text=str(text),
        font=font,
        fill=fill_text,
    )


def build_word_answer_sheet_image(variant_number, question_count):
    """
    Javoblar varaqasini rasm sifatida yaratadi.
    Variant raqami chizish vaqtida avtomatik bo‘yaladi.

    Bu yerda rasm ustidan keyin qidirish yoki taxminiy bo‘yash yo‘q.
    Doira qayerda chizilsa, bo‘yoq ham aynan o‘sha markazga tushadi.
    """

    canvas_width = 1000
    canvas_height = 1414

    image = Image.new("RGB", (canvas_width, canvas_height), WHITE)
    draw = ImageDraw.Draw(image)

    title_font = get_font(28, bold=True)
    subtitle_font = get_font(12, bold=False)
    header_font = get_font(14, bold=True)
    small_font = get_font(10, bold=False)
    bubble_font = get_font(12, bold=True)
    number_font = get_font(11, bold=True)
    black_font = get_font(13, bold=True)

    sheet_width_pt = 539.27
    sheet_height_pt = 747.89

    x0 = 45
    y0 = 95
    sheet_width_px = 910
    scale = sheet_width_px / sheet_width_pt
    sheet_height_px = int(sheet_height_pt * scale)

    # Title
    draw_centered_text(
        draw,
        [0, 18, canvas_width, 55],
        "JAVOBLAR VARAQASI",
        title_font,
        fill=RED,
    )

    draw_centered_text(
        draw,
        [0, 55, canvas_width, 75],
        "Titul varaq / Answer sheet",
        subtitle_font,
        fill=RED,
    )

    # Main outer sheet rectangle
    x1 = x0
    y1 = y0
    x2 = int(x0 + sheet_width_pt * scale)
    y2 = int(y0 + sheet_height_pt * scale)

    draw.rectangle([x1, y1, x2, y2], outline=RED, width=3)

    left_width_pt = sheet_width_pt * 0.72
    right_width_pt = sheet_width_pt * 0.28
    instruction_height_pt = 26

    divider_x, _ = pt_to_px(left_width_pt, 0, x0, y0, scale)
    instruction_y, _ = pt_to_px(0, sheet_height_pt - instruction_height_pt, x0, y0, scale)

    draw.line([divider_x, y1, divider_x, y2], fill=RED, width=3)
    draw.line([x1, instruction_y, divider_x, instruction_y], fill=RED, width=3)

    top_line_y, _ = pt_to_px(0, 20, x0, y0, scale)
    draw.line([x1, top_line_y, divider_x, top_line_y], fill=RED, width=3)

    draw_centered_text(
        draw,
        [x1, instruction_y, divider_x, y2],
        "Har bir savol uchun faqat bitta javobni to‘liq bo‘yang.",
        small_font,
        fill=RED,
    )

    # Answer bubbles
    columns = []
    numbers = list(range(1, question_count + 1))

    for start in range(0, question_count, 30):
        columns.append(numbers[start:start + 30])

    if not columns:
        columns = [[]]

    col_count = len(columns)
    col_width_pt = left_width_pt / col_count

    answer_area_height_pt = sheet_height_pt - instruction_height_pt
    header_height_pt = 20

    for col_index, column_numbers in enumerate(columns):
        col_x_pt = col_index * col_width_pt
        row_count = max(len(column_numbers), 1)

        available_height_pt = answer_area_height_pt - header_height_pt - 8
        row_gap_pt = min(18, available_height_pt / row_count)

        start_y_pt = header_height_pt + 13

        for row_index, number in enumerate(column_numbers):
            y_pt = start_y_pt + row_index * row_gap_pt

            num_x, num_y = pt_to_px(col_x_pt + 28, y_pt, x0, y0, scale)
            draw_centered_text(
                draw,
                [num_x - 16, num_y - 10, num_x + 16, num_y + 10],
                str(number),
                number_font,
                fill=RED,
            )

            bubble_start_x_pt = col_x_pt + 38
            bubble_gap_pt = 20
            bubble_radius = int(6.2 * scale)

            for answer_index, label in enumerate(ANSWER_LABELS):
                bubble_x_pt = bubble_start_x_pt + bubble_gap_pt * answer_index
                cx, cy = pt_to_px(bubble_x_pt, y_pt, x0, y0, scale)

                draw_circle_with_text(
                    draw=draw,
                    cx=cx,
                    cy=cy,
                    radius=bubble_radius,
                    text=label,
                    font=bubble_font,
                    outline=RED,
                    fill_text=RED,
                    width=2,
                )

    # Right panel: variant number
    rx_pt = left_width_pt
    rw_pt = right_width_pt

    right_x1, right_y1 = pt_to_px(rx_pt, 0, x0, y0, scale)
    right_x2, _ = pt_to_px(rx_pt + rw_pt, 0, x0, y0, scale)

    variant_title_y2 = y0 + int(38 * scale)

    draw_centered_text(
        draw,
        [right_x1, y0, right_x2, variant_title_y2],
        "Variant raqami",
        header_font,
        fill=RED,
    )

    right_padding_pt = 8
    grid_left_pt = rx_pt + right_padding_pt
    grid_right_pt = rx_pt + rw_pt - right_padding_pt
    grid_top_pt = 38
    grid_bottom_pt = 210
    grid_width_pt = grid_right_pt - grid_left_pt
    digit_col_width_pt = grid_width_pt / 3

    gx1, gy1 = pt_to_px(grid_left_pt, grid_top_pt, x0, y0, scale)
    gx2, gy2 = pt_to_px(grid_right_pt, grid_bottom_pt, x0, y0, scale)

    draw.rectangle([gx1, gy1, gx2, gy2], outline=RED, width=2)

    for i in range(1, 3):
        vx, _ = pt_to_px(grid_left_pt + digit_col_width_pt * i, grid_top_pt, x0, y0, scale)
        draw.line([vx, gy1, vx, gy2], fill=RED, width=2)

    header_bottom_pt = grid_top_pt + 25
    _, header_bottom_y = pt_to_px(0, header_bottom_pt, x0, y0, scale)
    draw.line([gx1, header_bottom_y, gx2, header_bottom_y], fill=RED, width=2)

    headers = ["Yuzlik", "O‘nlik", "Birlik"]

    for col_index, header in enumerate(headers):
        hx1, hy1 = pt_to_px(
            grid_left_pt + digit_col_width_pt * col_index,
            grid_top_pt,
            x0,
            y0,
            scale,
        )
        hx2, hy2 = pt_to_px(
            grid_left_pt + digit_col_width_pt * (col_index + 1),
            header_bottom_pt,
            x0,
            y0,
            scale,
        )

        draw_centered_text(
            draw,
            [hx1, hy1, hx2, hy2],
            header,
            small_font,
            fill=RED,
        )

    variant_digits = get_variant_digits(variant_number)

    row_start_y_pt = header_bottom_pt + 16
    row_gap_pt = 15.2
    digit_radius = int(6.1 * scale)
    fill_radius = int(digit_radius * 0.58)

    for col_index in range(3):
        col_center_x_pt = grid_left_pt + digit_col_width_pt * (col_index + 0.5)

        for digit in range(10):
            cy_pt = row_start_y_pt + digit * row_gap_pt
            cx, cy = pt_to_px(col_center_x_pt, cy_pt, x0, y0, scale)

            draw_circle_with_text(
                draw=draw,
                cx=cx,
                cy=cy,
                radius=digit_radius,
                text=str(digit),
                font=bubble_font,
                outline=RED,
                fill_text=RED,
                width=2,
            )

            # Variant raqamini shu doira chizilayotgan paytning o‘zida bo‘yaymiz.
            if variant_digits[col_index] == digit:
                draw.ellipse(
                    [
                        cx - fill_radius,
                        cy - fill_radius,
                        cx + fill_radius,
                        cy + fill_radius,
                    ],
                    fill=DARK_BLUE,
                )

    # Example note
    note_y1, _ = pt_to_px(rx_pt, 232, x0, y0, scale)
    note_y2, _ = pt_to_px(rx_pt, 258, x0, y0, scale)

    draw.line([right_x1, note_y2, right_x2, note_y2], fill=RED, width=2)

    draw_centered_text(
        draw,
        [right_x1, note_y1, right_x2, note_y2],
        "Masalan 1-variant uchun 001 bo‘yaladi",
        small_font,
        fill=RED,
    )

    # Student info area
    info_top_pt = 258
    row_heights_pt = [36, 52, 52, 52, 52]
    labels = [
        "O‘quvchi tomonidan\nto‘ldiriladi",
        "Familiya",
        "Ism",
        "Sinf",
        "Guruh",
    ]

    current_pt = info_top_pt

    for index, row_height_pt in enumerate(row_heights_pt):
        y_top, _ = pt_to_px(rx_pt, current_pt, x0, y0, scale)
        y_bottom, _ = pt_to_px(rx_pt, current_pt + row_height_pt, x0, y0, scale)

        draw.line([right_x1, y_top, right_x2, y_top], fill=RED, width=2)
        draw.line([right_x1, y_bottom, right_x2, y_bottom], fill=RED, width=2)

        text_color = BLACK if index == 0 else RED
        font = black_font if index == 0 else small_font

        draw_centered_text(
            draw,
            [right_x1, y_top, right_x2, y_bottom],
            labels[index],
            font,
            fill=text_color,
        )

        current_pt += row_height_pt

    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)

    return output


def add_answer_sheet_image_to_docx(
    document,
    variant_number,
    question_count,
    id_number=None,
    student_full_name="",
):
    """
    Javoblar varaqasini Word fayl oxiriga rasm ko‘rinishida qo‘shadi.

    Variant raqami alohida 3 xonali blokda bo‘yaladi.
    ID raqami alohida 4 xonali blokda bo‘yaladi.
    ID berilmasa, build_answer_sheet_image ichida variant raqami ID sifatida olinadi.
    O'quvchi ro'yxati bilan id_number berilsa, ID va Variant alohida ishlaydi.
    """

    section = document.add_section(WD_SECTION.NEW_PAGE)

    section.top_margin = Cm(0.5)
    section.bottom_margin = Cm(0.5)
    section.left_margin = Cm(0.5)
    section.right_margin = Cm(0.5)

    set_section_columns(section, 1)

    fake_variant = SimpleNamespace(
        variant_number=variant_number,
    )

    image_buffer = build_answer_sheet_image(
        variant=fake_variant,
        question_count=question_count,
        id_number=id_number,
        student_full_name=student_full_name,
    )

    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)

    run = paragraph.add_run()
    run.add_picture(image_buffer, width=Cm(19.0))


def build_variant_docx(
    title,
    variant_number,
    questions,
    shuffle_questions,
    shuffle_options,
    include_answer_sheet,
    id_number=None,
    student_full_name="",
    variant_label=None,
):
    document = Document()

    configure_document(document)

    add_title(document, title, variant_number, variant_label=variant_label)
    start_two_column_questions_section(document)

    variant_questions = list(questions)

    if shuffle_questions:
        random.shuffle(variant_questions)

    answer_key_rows = []

    for question_index, question in enumerate(variant_questions):
        output_question_number = question_index + 1
        options = [
            {
                "original_label": option["original_label"],
                "cell": option["cell"],
            }
            for option in question["options"]
        ]

        if shuffle_options:
            random.shuffle(options)

        correct_new_label = None

        for new_index, option in enumerate(options):
            new_label = ANSWER_LABELS[new_index]
            option["new_label"] = new_label

            if option["original_label"] == question["correct_original_label"]:
                correct_new_label = new_label

        if correct_new_label is None:
            correct_new_label = question["correct_original_label"]

        add_native_question(
            document=document,
            question_number=output_question_number,
            question_cell=question["question_cell"],
            option_items=options,
        )

        online_options = []

        for option in options:
            online_options.append({
                "label": option["new_label"],
                "original_label": option["original_label"],
                "content": build_online_cell_content(option["cell"]),
            })

        online_options = []

        for option in options:
            online_options.append({
                "label": option["new_label"],
                "original_label": option["original_label"],
                "content": build_online_cell_content(option["cell"]),
            })

        answer_key_rows.append({
            "variant": variant_number,
            "question_number": output_question_number,
            "correct_answer": correct_new_label,
            "source_row": question["source_row"],
            "source_id": question.get("source_id", str(question["source_row"])),
            "source_number": question.get("source_number", str(question["source_row"] - 1)),
            "source_file": question.get("source_file", ""),
            "question_content": build_online_cell_content(question["question_cell"]),
            "options": online_options,
        })

    if include_answer_sheet:
        add_answer_sheet_image_to_docx(
            document=document,
            variant_number=variant_number,
            question_count=len(variant_questions),
            id_number=id_number,
            student_full_name=student_full_name,
        )

    output = BytesIO()
    document.save(output)

    fixed_docx_bytes = repair_docx_duplicate_media_bytes(output.getvalue())
    output = BytesIO(fixed_docx_bytes)
    output.seek(0)

    return output, answer_key_rows


# ============================================================
# SAVED VARIANTS / ZIP / EXCEL
# ============================================================

def build_answer_key_matrix(all_answer_rows):
    """
    answer_rows ro'yxatini gorizontal jadvalga aylantiradi.

    Natija:
    [
        [variant_number, {1: "A", 2: "B", ...}],
        ...
    ], max_question_number
    """

    variant_map = defaultdict(dict)
    max_question_number = 0

    for row in all_answer_rows or []:
        try:
            variant_number = int(row.get("variant") or 0)
        except Exception:
            variant_number = 0

        try:
            question_number = int(row.get("question_number") or 0)
        except Exception:
            question_number = 0

        if variant_number <= 0 or question_number <= 0:
            continue

        correct_answer = normalize_key(row.get("correct_answer"))

        variant_map[variant_number][question_number] = correct_answer
        max_question_number = max(max_question_number, question_number)

    return sorted(variant_map.items(), key=lambda item: item[0]), max_question_number


def build_answer_keys_excel(title, all_answer_rows):
    """
    Javob kalitlarini gorizontal Excel formatda yaratadi.

    Ko'rinish:
    Variant raqami | 1-savol | 2-savol | ... | N-savol
    1              | A       | B       | ... | D
    2              | B       | D       | ... | A
    """

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Answer keys"

    variants, max_question_number = build_answer_key_matrix(all_answer_rows)

    headers = ["Variant raqami"] + [
        f"{question_number}-savol"
        for question_number in range(1, max_question_number + 1)
    ]

    sheet.append(headers)

    for variant_number, answers in variants:
        sheet.append([
            variant_number,
            *[
                compact_key(answers.get(question_number, ""))
                for question_number in range(1, max_question_number + 1)
            ],
        ])

    if any(normalize_key(row.get("correct_answer")) == "ALL" for row in all_answer_rows):
        sheet.append([FULL_CREDIT_NOTE])
        sheet.merge_cells(start_row=sheet.max_row, start_column=1, end_row=sheet.max_row, end_column=sheet.max_column)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    thin_side = Side(style="thin", color="000000")
    border = Border(
        left=thin_side,
        right=thin_side,
        top=thin_side,
        bottom=thin_side,
    )

    for row in sheet.iter_rows(
        min_row=1,
        max_row=sheet.max_row,
        min_col=1,
        max_col=sheet.max_column,
    ):
        for cell in row:
            cell.border = border
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )

    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = header_fill

    sheet.freeze_panes = "B2"

    # Screenshotdagi formatga yaqin: birinchi ustun kengroq, savol ustunlari ixcham.
    sheet.column_dimensions["A"].width = 16
    for column_index in range(2, sheet.max_column + 1):
        column_letter = sheet.cell(row=1, column=column_index).column_letter
        sheet.column_dimensions[column_letter].width = 11

    for row_index in range(1, sheet.max_row + 1):
        sheet.row_dimensions[row_index].height = 26

    if sheet.cell(sheet.max_row, 1).value == FULL_CREDIT_NOTE:
        sheet.row_dimensions[sheet.max_row].height = 90

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    return output


def build_answer_keys_docx(title, all_answer_rows):
    """
    Word javob kalitlarini ixcham 2 ustunli formatda yaratadi.

    Ko'rinish:
    Variant | To'g'ri javob
    1       | 1-A, 2-B, 3-C, ..., 30-D
    2       | 1-B, 2-C, 3-D, ..., 30-A
    """

    document = Document()

    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width = Cm(29.7)
    section.page_height = Cm(21.0)
    section.top_margin = Cm(0.8)
    section.bottom_margin = Cm(0.8)
    section.left_margin = Cm(0.8)
    section.right_margin = Cm(0.8)

    variants, max_question_number = build_answer_key_matrix(all_answer_rows)

    if max_question_number <= 0 or not variants:
        document.add_paragraph("Javob kalitlari topilmadi.")
        output = BytesIO()
        document.save(output)
        output.seek(0)
        return output

    if any(normalize_key(row.get("correct_answer")) == "ALL" for row in all_answer_rows):
        document.add_paragraph(FULL_CREDIT_NOTE)

    table = document.add_table(rows=len(variants) + 1, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    table.cell(0, 0).text = "Variant"
    table.cell(0, 1).text = "To‘g‘ri javob"

    for row_index, (variant_number, answers) in enumerate(variants, start=1):
        answer_pairs = []

        for question_number in range(1, max_question_number + 1):
            answer = compact_key(answers.get(question_number, ""))
            answer_pairs.append(f"{question_number}-{answer}" if answer else f"{question_number}-")

        table.cell(row_index, 0).text = str(variant_number)
        table.cell(row_index, 1).text = ", ".join(answer_pairs)

    for row_index, row in enumerate(table.rows):
        row.cells[0].width = Cm(3.0)
        row.cells[1].width = Cm(24.0)

        for cell_index, cell in enumerate(row.cells):
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)

                for run in paragraph.runs:
                    run.font.name = OUTPUT_FONT_NAME
                    run.font.size = Pt(10)
                    if row_index == 0:
                        run.bold = True

    output = BytesIO()
    document.save(output)
    output.seek(0)

    return output

def build_variant_docx_job(job):
    variant_number = job["variant_number"]

    docx_buffer, answer_rows = build_variant_docx(
        title=job["title"],
        variant_number=variant_number,
        questions=job["questions"],
        shuffle_questions=job["shuffle_questions"],
        shuffle_options=job["shuffle_options"],
        include_answer_sheet=False,  # savollar fayliga javob varaqasi qo‘shilmaydi
    )

    answer_key = {
        str(row["question_number"]): row["correct_answer"]
        for row in answer_rows
    }

    return {
        "variant_number": variant_number,
        "filename": f"native_test_{job['native_test_id']}_variant_{variant_number}.docx",
        "docx_bytes": docx_buffer.getvalue(),
        "answer_rows": answer_rows,
        "answer_key": answer_key,
    }


def save_variants_for_native_test(native_test, questions):
    """
    60-100 variant yaratish uchun real speed fix.

    Variant DOCXlar avval parallel tayyorlanadi, keyin DB/file storage'ga tartib bilan yoziladi.
    Agar parallel buildda muammo bo'lsa, avtomatik sequential fallback ishlaydi.
    """

    if any(":" in key for key in (native_test.source_questions or {})):
        raise ValueError("Ko'p bazali testni qayta yaratish uchun bazalarni qayta yuklang.")
    prepare_questions(native_test, questions)

    jobs = [
        {
            "native_test_id": native_test.id,
            "title": native_test_paper_title(native_test),
            "variant_number": variant_number,
            "questions": questions,
            "shuffle_questions": native_test.shuffle_questions,
            "shuffle_options": native_test.shuffle_options,
            "include_answer_sheet": False,
        }
        for variant_number in range(1, native_test.variant_count + 1)
    ]

    if native_test.variant_count >= 10 and VARIANT_BUILD_WORKERS > 1:
        try:
            with ThreadPoolExecutor(max_workers=VARIANT_BUILD_WORKERS) as executor:
                built_variants = list(executor.map(build_variant_docx_job, jobs))
        except Exception:
            built_variants = [build_variant_docx_job(job) for job in jobs]
    else:
        built_variants = [build_variant_docx_job(job) for job in jobs]

    built_variants.sort(key=lambda item: item["variant_number"])

    # Build all DOCX files before replacing the saved variants. If building
    # fails, the existing variants remain available.
    with transaction.atomic():
        native_test.variants.all().delete()

        for item in built_variants:
            variant = WordNativeVariant(
                native_test=native_test,
                variant_number=item["variant_number"],
                answer_key=item["answer_key"],
                answer_rows=item["answer_rows"],
            )

            variant.docx_file.save(
                item["filename"],
                ContentFile(item["docx_bytes"]),
                save=False,
            )

            variant.save()

        native_test.question_count = len(questions)
        native_test.save(update_fields=["question_count", "updated_at"])

def build_zip_from_saved_variants(native_test):
    """
    Variantlar ZIP faylini yaratadi.

    Priority:
    1) word_native_zip_builder.build_enhanced_zip_from_saved_variants()
       - alohida variant DOCX fayllarini saqlaydi;
       - barcha variantlarni bitta Wordga OOXML darajasida merge qiladi;
       - javob varaqalarini bitta Wordga jamlaydi;
       - answer_keys.xlsx va answer_keys.docx gorizontal formatda beradi.
    2) Agar enhanced builder importida muammo bo'lsa, fallback ham gorizontal answer key yaratadi.
    """

    try:
        from exams.services.word_native_zip_builder import build_enhanced_zip_from_saved_variants
        return build_enhanced_zip_from_saved_variants(native_test)
    except ImportError:
        # Safe fallback: eski ZIP structure, lekin answer_keys baribir gorizontal.
        zip_buffer = BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_STORED) as zip_file:
            all_answer_rows = []

            for variant in native_test.variants.all().order_by("variant_number"):
                if variant.docx_file:
                    variant.docx_file.open("rb")

                    try:
                        zip_file.writestr(
                            f"variant_{variant.variant_number}.docx",
                            variant.docx_file.read(),
                        )
                    finally:
                        variant.docx_file.close()

                all_answer_rows.extend(variant.answer_rows or [])

            answer_key_excel = build_answer_keys_excel(
                title=native_test.title,
                all_answer_rows=all_answer_rows,
            )
            zip_file.writestr("answer_keys.xlsx", answer_key_excel.getvalue())

            answer_key_word = build_answer_keys_docx(
                title=native_test.title,
                all_answer_rows=all_answer_rows,
            )
            zip_file.writestr("answer_keys.docx", answer_key_word.getvalue())

        zip_buffer.seek(0)
        return zip_buffer

def make_safe_filename(value):
    safe_value = "".join(
        char if char.isalnum() or char in ["-", "_"] else "_"
        for char in value
    )

    return safe_value or "test_variants"


# ============================================================
# WORD NATIVE TEST VIEWS
# ============================================================

def word_native_random_import_view(request):
    if request.method == "POST":
        form = WordNativeImportForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["word_file"]

            from exams.services.word_file_converter import prepare_uploaded_word_file
            try:
                uploaded_file = prepare_uploaded_word_file(
                    uploaded_file,
                    field_label="Word fayl",
                )
            except ValueError as error:
                messages.error(request, str(error))
                return render(
                    request,
                    "exams/question_set_import_word_native.html",
                    {"form": form},
                )

            native_test = WordNativeTest.objects.create(
                title=form.cleaned_data["title"],
                subject=form.cleaned_data["subject"],
                original_file=uploaded_file,
                variant_count=form.cleaned_data["variant_count"],
                shuffle_questions=form.cleaned_data["shuffle_questions"],
                shuffle_options=form.cleaned_data["shuffle_options"],
                include_answer_sheet=form.cleaned_data["include_answer_sheet"],
            )

            try:
                questions = parse_native_questions_from_docx(native_test.original_file.path)

                save_variants_for_native_test(
                    native_test=native_test,
                    questions=questions,
                )

                messages.success(
                    request,
                    f"{native_test.title} uchun {native_test.variant_count} ta variant yaratildi."
                )

                return redirect(
                    "word_native_test_detail",
                    native_test_id=native_test.id,
                )

            except ValueError as error:
                native_test.delete()
                messages.error(request, str(error))

    else:
        form = WordNativeImportForm()

    return render(
        request,
        "exams/question_set_import_word_native.html",
        {
            "form": form,
        }
    )


def word_native_test_list_view(request):
    native_tests = WordNativeTest.objects.all().order_by("-created_at")

    return render(
        request,
        "exams/word_native_test_list.html",
        {
            "native_tests": native_tests,
        }
    )


def word_native_test_detail_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)
    variants = native_test.variants.all().order_by("variant_number")

    return render(
        request,
        "exams/word_native_test_detail.html",
        {
            "native_test": native_test,
            "variants": variants,
        }
    )


def word_native_test_edit_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)

    if request.method == "POST":
        form = WordNativeTestEditForm(request.POST, instance=native_test)

        if form.is_valid():
            native_test = form.save()

            try:
                questions = parse_native_questions_from_docx(native_test.original_file.path)

                save_variants_for_native_test(
                    native_test=native_test,
                    questions=questions,
                )

                messages.success(
                    request,
                    "Test yangilandi va variantlar qayta yaratildi."
                )

                return redirect(
                    "word_native_test_detail",
                    native_test_id=native_test.id,
                )

            except ValueError as error:
                messages.error(request, str(error))

    else:
        form = WordNativeTestEditForm(instance=native_test)

    return render(
        request,
        "exams/word_native_test_edit.html",
        {
            "form": form,
            "native_test": native_test,
        }
    )


def word_native_test_delete_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)

    if request.method == "POST":
        native_test.delete()
        messages.success(request, "Word test o‘chirildi.")
        return redirect("word_native_test_list")

    return render(
        request,
        "exams/word_native_test_confirm_delete.html",
        {
            "native_test": native_test,
        }
    )


def word_native_variant_download_view(request, variant_id):
    variant = get_object_or_404(WordNativeVariant, id=variant_id)

    if not variant.docx_file:
        return HttpResponse("Variant fayli topilmadi.", status=404)

    variant.docx_file.open("rb")

    try:
        file_content = variant.docx_file.read()
    finally:
        variant.docx_file.close()

    from exams.services.print_layout import reflow_wide_answer_tables
    file_content = reflow_wide_answer_tables(file_content)
    response = HttpResponse(
        file_content,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = content_disposition_header(
        True, filename=native_test_download_name(variant.native_test, f"variant {variant.variant_number}", "docx")
    )

    return response


def word_native_zip_download_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)

    zip_buffer = build_zip_from_saved_variants(native_test)
    response = HttpResponse(
        zip_buffer.getvalue(),
        content_type="application/zip",
    )

    response["Content-Disposition"] = content_disposition_header(
        True, filename=native_test_download_name(native_test, "variantlar", "zip")
    )

    return response


# ============================================================
# SCAN / OMR
# ============================================================

def is_supported_scan_image(filename):
    extension = os.path.splitext(filename.lower())[1]

    return extension in [
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
    ]


def extract_scan_files(uploaded_file):
    filename = uploaded_file.name

    if filename.lower().endswith(".rar"):
        from exams.services.scan_archives import extract_rar_scan_files
        return extract_rar_scan_files(uploaded_file.read(), is_supported_scan_image)

    if filename.lower().endswith(".zip"):
        files = []

        zip_bytes = uploaded_file.read()
        zip_buffer = BytesIO(zip_bytes)

        with zipfile.ZipFile(zip_buffer, "r") as zip_file:
            for member_name in zip_file.namelist():
                if member_name.endswith("/"):
                    continue

                if not is_supported_scan_image(member_name):
                    continue

                image_bytes = zip_file.read(member_name)

                files.append((
                    os.path.basename(member_name),
                    image_bytes,
                ))

        if not files:
            raise ValueError("ZIP ichida rasm topilmadi. .jpg, .jpeg, .png yoki .webp bo‘lishi kerak.")

        return files

    if is_supported_scan_image(filename):
        return [
            (
                os.path.basename(filename),
                uploaded_file.read(),
            )
        ]

    raise ValueError("Faqat .jpg, .jpeg, .png, .webp, .zip yoki .rar yuklang.")


def compare_detected_answers_with_key(detected_answers, answer_key):
    if not answer_key or not all(normalize_key(v) for v in answer_key.values()):
        raise ValueError(PENDING_MESSAGE)
    correct_count = 0
    wrong_questions = []
    blank_questions = []
    multiple_questions = []

    total_questions = len(answer_key)

    for question_number_text, correct_answer in answer_key.items():
        detected_answer = detected_answers.get(str(question_number_text), "BLANK")

        if answer_is_correct(detected_answer, correct_answer):
            correct_count += 1
            continue

        if detected_answer == "BLANK":
            blank_questions.append(int(question_number_text))
            continue

        if detected_answer == "MULTIPLE":
            multiple_questions.append(int(question_number_text))
            continue

        wrong_questions.append(int(question_number_text))

    blank_count = len(blank_questions)
    multiple_count = len(multiple_questions)
    wrong_count = len(wrong_questions) + blank_count + multiple_count

    score_percent = 0

    if total_questions:
        score_percent = round(correct_count / total_questions * 100, 2)

    return {
        "total_questions": total_questions,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "blank_count": blank_count,
        "multiple_count": multiple_count,
        "wrong_questions": wrong_questions,
        "blank_questions": blank_questions,
        "multiple_questions": multiple_questions,
        "score_percent": score_percent,
    }


def word_native_check_upload_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)
    if request.method == "POST" and not test_key_ready(native_test):
        return HttpResponse(PENDING_MESSAGE, status=400)

    if request.method == "POST":
        form = WordNativeScanUploadForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["scan_file"]
            fill_threshold = form.cleaned_data["fill_threshold"]

            try:
                scan_files = extract_scan_files(uploaded_file)

                session = WordNativeScanSession.objects.create(
                    native_test=native_test,
                )

                for file_name, image_bytes in scan_files:
                    try:
                        omr_result = process_answer_sheet_image_bytes(
                            image_bytes=image_bytes,
                            question_count=native_test.question_count,
                            fill_threshold=fill_threshold,
                        )

                        sheet_results = omr_result.get("sheets") or [omr_result]
                        multi_sheet = len(sheet_results) > 1

                        for sheet_result in sheet_results:
                            sheet_index = sheet_result.get("sheet_index")
                            result_file_name = file_name

                            if multi_sheet:
                                result_file_name = f"{file_name} · A5-{sheet_index}"

                            detected_variant_number = sheet_result.get("variant_number")
                            detected_id_number = sheet_result.get("id_number")
                            detected_answers = sheet_result.get("detected_answers", {})

                            if detected_variant_number is None:
                                WordNativeScanResult.objects.create(
                                    session=session,
                                    file_name=result_file_name,
                                    detected_id_number=detected_id_number,
                                    detected_answers=detected_answers,
                                    total_questions=native_test.question_count,
                                    status="error",
                                    error_message="Variant raqami aniqlanmadi.",
                                )
                                continue

                            variant = native_test.variants.filter(
                                variant_number=detected_variant_number,
                            ).first()

                            if not variant and detected_id_number is not None:
                                variant = native_test.variants.filter(
                                    student_id_number=detected_id_number,
                                ).first()

                            if not variant:
                                WordNativeScanResult.objects.create(
                                    session=session,
                                    file_name=result_file_name,
                                    detected_variant_number=detected_variant_number,
                                    detected_id_number=detected_id_number,
                                    detected_answers=detected_answers,
                                    total_questions=native_test.question_count,
                                    status="error",
                                    error_message=f"{detected_variant_number}-variant bazada topilmadi.",
                                )
                                continue

                            comparison = compare_detected_answers_with_key(
                                detected_answers=detected_answers,
                                answer_key=variant.answer_key,
                            )

                            WordNativeScanResult.objects.create(
                                session=session,
                                variant=variant,
                                file_name=result_file_name,
                                detected_variant_number=detected_variant_number,
                                detected_id_number=detected_id_number,
                                detected_answers=detected_answers,
                                total_questions=comparison["total_questions"],
                                correct_count=comparison["correct_count"],
                                wrong_count=comparison["wrong_count"],
                                blank_count=comparison["blank_count"],
                                multiple_count=comparison["multiple_count"],
                                wrong_questions=comparison["wrong_questions"],
                                blank_questions=comparison["blank_questions"],
                                multiple_questions=comparison["multiple_questions"],
                                score_percent=comparison["score_percent"],
                                status="ok",
                            )

                    except Exception as error:
                        WordNativeScanResult.objects.create(
                            session=session,
                            file_name=file_name,
                            total_questions=native_test.question_count,
                            status="error",
                            error_message=str(error),
                        )

                messages.success(request, "Javoblar varaqalari tekshirildi.")

                return redirect(
                    "word_native_scan_result",
                    session_id=session.id,
                )

            except ValueError as error:
                messages.error(request, str(error))

    else:
        form = WordNativeScanUploadForm()

    return render(
        request,
        "exams/word_native_check_upload.html",
        {
            "native_test": native_test,
            "form": form,
        }
    )


# ============================================================
# SCAN RESULTS / REPORTS
# ============================================================

def get_scan_result_sort_key(result):
    """
    Tekshiruv natijalarini eng yaxshi natijadan eng past natijagacha saralaydi.

    Tartib:
    1) OK natijalar yuqorida, error natijalar pastda;
    2) correct_count kamayish tartibida;
    3) score_percent kamayish tartibida;
    4) wrong_count kamroq bo'lgan natija yuqoriroqda;
    5) teng bo'lsa file_name/id bo'yicha barqaror tartib.
    """

    status_rank = 0 if getattr(result, "status", None) == "ok" else 1

    try:
        correct_count = int(getattr(result, "correct_count", 0) or 0)
    except Exception:
        correct_count = 0

    try:
        score_percent = float(getattr(result, "score_percent", 0) or 0)
    except Exception:
        score_percent = 0

    try:
        wrong_count = int(getattr(result, "wrong_count", 0) or 0)
    except Exception:
        wrong_count = 0

    file_name = str(getattr(result, "file_name", "") or "")

    try:
        result_id = int(getattr(result, "id", 0) or 0)
    except Exception:
        result_id = 0

    return (
        status_rank,
        -correct_count,
        -score_percent,
        wrong_count,
        file_name,
        result_id,
    )


def get_sorted_scan_results(session):
    results = list(session.results.all())
    results.sort(key=get_scan_result_sort_key)
    return results

def get_effective_detected_answers(result):
    answers = dict(result.detected_answers or {})
    answers.update(result.manual_answer_corrections or {})
    return answers


def build_result_payload(result):
    detected_summary = []
    answer_key_summary = []
    correct_questions = []
    wrong_questions_all = []

    total_questions = result.total_questions or 0

    for question_number in range(1, total_questions + 1):
        question_key = str(question_number)

        detected_answer = get_effective_detected_answers(result).get(question_key, "-")

        if result.variant and result.variant.answer_key:
            correct_answer = result.variant.answer_key.get(question_key, "-")
        else:
            correct_answer = "-"

        is_correct = answer_is_correct(detected_answer, correct_answer)

        if is_correct:
            correct_questions.append(question_number)
        else:
            wrong_questions_all.append(question_number)

        detected_summary.append({
            "question_number": question_number,
            "answer": detected_answer,
            "is_correct": is_correct,
        })

        answer_key_summary.append({
            "question_number": question_number,
            "answer": key_label(correct_answer),
        })

    invalid_questions = sorted(
        set(
            list(result.blank_questions)
            + list(result.multiple_questions)
        )
    )

    return {
        "result": result,
        "detected_summary": detected_summary,
        "answer_key_summary": answer_key_summary,
        "correct_questions": correct_questions,
        "wrong_questions_all": wrong_questions_all,
        "invalid_questions": invalid_questions,
        "invalid_count": len(invalid_questions),
    }


def word_native_scan_result_view(request, session_id):
    session = get_object_or_404(WordNativeScanSession, id=session_id)
    results = get_sorted_scan_results(session)

    prepared_results = [
        build_result_payload(result)
        for result in results
    ]

    question_stats = {}

    for result in results:
        if result.status != "ok":
            continue

        for question_number in range(1, result.total_questions + 1):
            q = str(question_number)

            if q not in question_stats:
                question_stats[q] = {
                    "question_number": question_number,
                    "total": 0,
                    "correct": 0,
                    "wrong": 0,
                    "blank": 0,
                    "multiple": 0,
                }

            question_stats[q]["total"] += 1

            detected = get_effective_detected_answers(result).get(q, "BLANK")
            correct = result.variant.answer_key.get(q) if result.variant else None

            if answer_is_correct(detected, correct):
                question_stats[q]["correct"] += 1
            elif detected == "BLANK":
                question_stats[q]["blank"] += 1
                question_stats[q]["wrong"] += 1
            elif detected == "MULTIPLE":
                question_stats[q]["multiple"] += 1
                question_stats[q]["wrong"] += 1
            else:
                question_stats[q]["wrong"] += 1

    question_stats_list = list(question_stats.values())

    question_stats_list.sort(
        key=lambda item: item["wrong"],
        reverse=True,
    )

    return render(
        request,
        "exams/word_native_check_results.html",
        {
            "session": session,
            "results": results,
            "prepared_results": prepared_results,
            "question_stats": question_stats_list,
        }
    )


def join_numbers(values):
    if not values:
        return "-"

    return ", ".join(str(value) for value in values)


def join_answer_pairs(answer_items):
    if not answer_items:
        return "-"

    pairs = []

    for item in answer_items:
        pairs.append(f"{item['question_number']}-{item['answer']}")

    return ", ".join(pairs)


def get_original_question_cell_map(native_test):
    try:
        questions = parse_native_questions_from_docx(native_test.original_file.path)
    except (OSError, ValueError):
        return {}
    result = {}
    for question in questions:
        key = str(question["source_row"])
        if any(":" in source for source in (native_test.source_questions or {})):
            key = "1:" + key
        result[key] = question["question_cell"]
    return result


def copy_original_question_cell_to_result_cell(source_cell, target_cell, size=8):
    """
    Original Word jadvalidagi savol cell'ini natija Word jadvalidagi cell'ga ko'chiradi.
    Oddiy text emas: paragraph/run/equation/image relationshiplari maksimal saqlanadi.
    """

    if source_cell is None:
        return False

    try:
        target_cell.text = ""
        source_paragraphs = list(source_cell.paragraphs)

        if not source_paragraphs:
            fallback_text = get_cell_text_for_online(source_cell)
            if fallback_text:
                set_docx_cell_text(target_cell, fallback_text, bold=False, size=size)
                return True
            return False

        first = True

        for source_paragraph in source_paragraphs:
            if first:
                target_paragraph = target_cell.paragraphs[0]
                target_paragraph.text = ""
            else:
                target_paragraph = target_cell.add_paragraph()

            target_paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            target_paragraph.paragraph_format.space_before = Pt(0)
            target_paragraph.paragraph_format.space_after = Pt(0)
            target_paragraph.paragraph_format.line_spacing = 1.0

            copied = append_source_paragraph_to_target(
                source_paragraph=source_paragraph,
                target_paragraph=target_paragraph,
            )

            if not copied:
                fallback_text = source_paragraph.text or ""
                if fallback_text:
                    run = target_paragraph.add_run(fallback_text)
                    run.font.name = OUTPUT_FONT_NAME
                    run.font.size = Pt(size)

            force_run_style_in_xml(
                target_paragraph._p,
                font_name=OUTPUT_FONT_NAME,
                font_size_pt=size,
            )

            first = False

        return True
    except Exception:
        return False


def set_docx_cell_text(cell, text, bold=False, size=9):
    cell.text = ""

    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = paragraph.add_run(str(text))
    run.bold = bold
    run.font.name = OUTPUT_FONT_NAME
    run.font.size = Pt(size)



def get_answer_row_map_for_variant(variant):
    answer_row_map = {}

    for row in getattr(variant, "answer_rows", None) or []:
        try:
            question_number = int(row.get("question_number") or 0)
        except Exception:
            question_number = 0

        if question_number > 0:
            answer_row_map[question_number] = row

    return answer_row_map


def get_question_text_full_from_answer_row(answer_row):
    question_content = (answer_row or {}).get("question_content") or {}
    text = str(question_content.get("text") or "").strip()
    text = " ".join(text.split())

    if not text:
        return "Matn ko‘rinmadi: savol formula yoki rasm ko‘rinishida bo‘lishi mumkin"

    return text


def get_question_text_preview_from_answer_row(answer_row, max_length=None):
    # Backward-compatible nom. Endi savol matni qisqartirilmaydi.
    return get_question_text_full_from_answer_row(answer_row)

def build_original_question_usage_stats(results):
    """
    Random variantlarda savol raqamlari almashgani uchun statistika variantdagi
    1-, 2-, 3-savol bo'yicha emas, original yuklangan Word/test bazadagi source_row
    bo'yicha jamlanadi.
    """

    stats = {}

    for result in results:
        if result.status != "ok" or not result.variant:
            continue

        answer_row_map = get_answer_row_map_for_variant(result.variant)

        for question_number in range(1, (result.total_questions or 0) + 1):
            answer_row = answer_row_map.get(question_number, {})
            source_row = answer_row.get("source_row")

            if source_row in [None, ""]:
                source_key = f"variant-{result.variant.variant_number}-question-{question_number}"
                source_sort = 10_000_000 + question_number
                source_row_text = "-"
            else:
                source_key = str(answer_row.get("source_id", source_row))

                try:
                    source_sort = int(source_row)
                except Exception:
                    source_sort = 10_000_000

                source_row_text = str(source_row)

            if source_key not in stats:
                stats[source_key] = {
                    "source_key": source_key,
                    "source_sort": source_sort,
                    "source_row": source_row_text,
                    "source_number": answer_row.get("source_number"),
                    "source_file": answer_row.get("source_file", ""),
                    "base_question_number": None,
                    "question_text": get_question_text_full_from_answer_row(answer_row),
                    "total": 0,
                    "attempted": 0,
                    "correct": 0,
                    "wrong": 0,
                    "blank": 0,
                    "multiple": 0,
                    "correct_percent": 0,
                    "attempt_percent": 0,
                }

            item = stats[source_key]
            item["total"] += 1

            q_text = str(question_number)
            detected = get_effective_detected_answers(result).get(q_text, "BLANK")
            correct = result.variant.answer_key.get(q_text) if result.variant and result.variant.answer_key else None

            if detected not in [None, "", "BLANK"]:
                item["attempted"] += 1

            if answer_is_correct(detected, correct):
                item["correct"] += 1
            elif detected == "BLANK":
                item["blank"] += 1
                item["wrong"] += 1
            elif detected == "MULTIPLE":
                item["multiple"] += 1
                item["wrong"] += 1
            else:
                item["wrong"] += 1

    stats_list = list(stats.values())
    stats_list.sort(key=lambda item: (item["source_sort"], item["source_key"]))

    for index, item in enumerate(stats_list, start=1):
        item["base_question_number"] = index

        if item["total"]:
            item["correct_percent"] = round(item["correct"] / item["total"] * 100, 2)
            item["attempt_percent"] = round(item["attempted"] / item["total"] * 100, 2)

    return stats_list


def get_original_question_usage_rankings(results, limit=None):
    """
    Asl testdagi eng ko'p va eng kam to'g'ri ishlangan savollarning TOP ro'yxatini qaytaradi.
    """

    stats_list = build_original_question_usage_stats(results)

    if not stats_list:
        return [], [], []

    limit = max(1, int(limit or 5))
    most_correct = sorted(
        stats_list,
        key=lambda item: (
            -item["correct"],
            -item["correct_percent"],
            item["source_sort"],
            item["source_key"],
        ),
    )[:limit]
    least_correct = sorted(
        stats_list,
        key=lambda item: (
            item["correct"],
            item["correct_percent"],
            item["source_sort"],
            item["source_key"],
        ),
    )[:limit]

    return most_correct, least_correct, stats_list

def add_question_usage_table_to_docx(document, title, items, question_cell_map=None):
    title_paragraph = document.add_paragraph()
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT

    title_run = title_paragraph.add_run(title)
    title_run.bold = True
    title_run.font.name = OUTPUT_FONT_NAME
    title_run.font.size = Pt(12)

    table = document.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    table.autofit = True

    headers = [
        "T/R",
        "Bazadagi savol raqami",
        "Savol matni",
        "Jami ishlaganlar soni",
        "To‘g‘ri ishlaganlar soni",
        "Foizi",
    ]

    for index, header in enumerate(headers):
        set_docx_cell_text(
            table.rows[0].cells[index],
            header,
            bold=True,
            size=8,
        )

    if not items:
        row_cells = table.add_row().cells
        set_docx_cell_text(row_cells[0], "-", size=8)
        set_docx_cell_text(row_cells[1], "Ma'lumot topilmadi", size=8)
        return

    for order, item in enumerate(items, start=1):
        row_cells = table.add_row().cells

        set_docx_cell_text(row_cells[0], order, bold=False, size=8)
        number_label = item.get("source_number") or item["base_question_number"]
        if item.get("source_file"):
            number_label = f"{item['source_file']} / {number_label}"
        set_docx_cell_text(row_cells[1], number_label, bold=False, size=8)

        source_row = item.get("source_key", item.get("source_row"))
        source_cell = None

        if question_cell_map:
            source_cell = question_cell_map.get(source_row)

            if source_cell is None:
                try:
                    source_cell = question_cell_map.get(int(source_row))
                except Exception:
                    source_cell = None

        copied = copy_original_question_cell_to_result_cell(
            source_cell=source_cell,
            target_cell=row_cells[2],
            size=8,
        )

        if not copied:
            set_docx_cell_text(row_cells[2], item["question_text"], bold=False, size=8)

        set_docx_cell_text(row_cells[3], item["total"], bold=False, size=8)
        set_docx_cell_text(row_cells[4], item["correct"], bold=False, size=8)
        set_docx_cell_text(row_cells[5], f'{item["correct_percent"]}%', bold=False, size=8)

    document.add_paragraph("")

def add_original_question_usage_analysis_to_docx(document, results, native_test=None):
    most_correct, least_correct, _ = get_original_question_usage_rankings(results)
    question_cell_map = get_original_question_cell_map(native_test) if native_test else {}

    document.add_page_break()

    stats_title = document.add_paragraph()
    stats_title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    stats_run = stats_title.add_run("ORIGINAL TEST BAZASI BO‘YICHA SAVOL TAHLILI")
    stats_run.bold = True
    stats_run.font.name = OUTPUT_FONT_NAME
    stats_run.font.size = Pt(14)

    add_question_usage_table_to_docx(
        document=document,
        title="Eng ko‘p to‘g‘ri ishlangan TOP 5 savol",
        items=most_correct,
        question_cell_map=question_cell_map,
    )

    add_question_usage_table_to_docx(
        document=document,
        title="Eng kam to‘g‘ri ishlangan TOP 5 savol",
        items=least_correct,
        question_cell_map=question_cell_map,
    )

def scan_results_download_filename(session, extension):
    return native_test_download_name(session.native_test, "natijalari", extension)


def get_result_question_lists(result):
    """Hisobot uchun o'quvchining to'g'ri va xato savollarini amaldagi javoblardan tuzadi."""
    if result.status != "ok" or not result.variant:
        return "-", "-"

    detected_answers = get_effective_detected_answers(result)
    answer_key = result.variant.answer_key or {}
    correct_questions = []
    wrong_questions = []

    for question_number in range(1, (result.total_questions or 0) + 1):
        question_key = str(question_number)
        detected = detected_answers.get(question_key, "BLANK")
        correct = answer_key.get(question_key)

        if answer_is_correct(detected, correct):
            correct_questions.append(str(question_number))
        elif detected == "MULTIPLE":
            wrong_questions.append(f"{question_number} (ko'p belgilangan)")
        elif detected in [None, "", "BLANK", "-"]:
            wrong_questions.append(f"{question_number} (bo'sh)")
        else:
            wrong_questions.append(str(question_number))

    return ", ".join(correct_questions) or "-", ", ".join(wrong_questions) or "-"


def build_scan_results_docx(session):
    document = Document()

    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    old_width = section.page_width
    old_height = section.page_height
    section.page_width = old_height
    section.page_height = old_width
    section.top_margin = Cm(1.0)
    section.bottom_margin = Cm(1.0)
    section.left_margin = Cm(1.0)
    section.right_margin = Cm(1.0)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title.add_run("TEKSHIRUV NATIJALARI")
    title_run.bold = True
    title_run.font.name = OUTPUT_FONT_NAME
    title_run.font.size = Pt(18)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.add_run(f"{session.native_test.title} · Session #{session.id}")
    subtitle_run.font.name = OUTPUT_FONT_NAME
    subtitle_run.font.size = Pt(12)

    document.add_paragraph("")
    results = get_sorted_scan_results(session)
    table = document.add_table(rows=1, cols=6)
    table.style = "Table Grid"
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    column_widths = [Cm(1.1), Cm(4.3), Cm(2.1), Cm(1.9), Cm(8.0), Cm(8.0)]
    headers = [
        "T/R",
        "Fayl",
        "Natija",
        "Foiz",
        "To'g'ri ishlangan savollar",
        "Xato ishlangan savollar",
    ]

    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.width = column_widths[index]
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_docx_cell_text(cell, header, bold=True, size=9)

    for order, result in enumerate(results, start=1):
        cells = table.add_row().cells
        correct_questions, wrong_questions = get_result_question_lists(result)
        values = [
            str(order),
            " ".join(filter(None, [result.student_first_name, result.student_family_name])) or os.path.splitext(os.path.basename(result.file_name or ""))[0],
            f"{result.correct_count}/{result.total_questions}" if result.status == "ok" else "-",
            f"{result.score_percent}%" if result.status == "ok" else "-",
            correct_questions,
            wrong_questions,
        ]
        for index, value in enumerate(values):
            cell = cells[index]
            cell.width = column_widths[index]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_docx_cell_text(cell, value or "-", bold=False, size=9 if index >= 4 else 11)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(0)
                paragraph.paragraph_format.line_spacing = 1.0

    if any(result.variant and any(normalize_key(value) == "ALL"
                                  for value in (result.variant.answer_key or {}).values())
           for result in results):
        note = document.add_table(rows=1, cols=1)
        set_docx_cell_text(note.cell(0, 0), key_label("ALL"), bold=False, size=9)

    add_original_question_usage_analysis_to_docx(document, results, native_test=session.native_test)

    output = BytesIO()
    document.save(output)
    output.seek(0)
    return output


def least_worked_questions_download_filename(session, extension):
    return native_test_download_name(session.native_test, "eng kam ishlangan savollar", extension)


def build_least_worked_questions_docx(session):
    """Mavjud variant dizaynida savollarni kamdan ko'p to'g'ri ishlanganigacha tuzadi."""
    native_test = session.native_test
    questions = parse_native_questions_from_docx(native_test.original_file.path)
    usage_stats = build_original_question_usage_stats(get_sorted_scan_results(session))
    stats_by_source = {item["source_key"]: item for item in usage_stats}
    source_catalog = native_test.source_questions or {}

    def source_key_for_question(question):
        source_row = str(question.get("source_row", ""))
        source_id = str(question.get("source_id", source_row))
        candidates = [source_id, source_row]
        if any(":" in str(source) for source in source_catalog):
            candidates.insert(0, f"1:{source_row}")
        for candidate in candidates:
            if candidate in stats_by_source or candidate in source_catalog:
                return candidate
        return source_id or source_row

    indexed_questions = []
    for original_order, question in enumerate(questions):
        source_key = source_key_for_question(question)
        stats = stats_by_source.get(source_key, {})
        catalog_item = source_catalog.get(source_key, {})
        catalog_answer = normalize_key(catalog_item.get("answer"))
        if catalog_answer:
            question["correct_original_label"] = catalog_answer
        indexed_questions.append((
            stats.get("correct", 0),
            stats.get("correct_percent", 0),
            stats.get("source_sort", original_order),
            source_key,
            original_order,
            question,
        ))

    indexed_questions.sort(key=lambda item: item[:-1])
    questions_in_least_worked_order = [item[-1] for item in indexed_questions]

    docx_buffer, _answer_rows = build_variant_docx(
        title=native_test_paper_title(native_test),
        variant_number=1,
        questions=questions_in_least_worked_order,
        shuffle_questions=False,
        shuffle_options=native_test.shuffle_options,
        include_answer_sheet=False,
        variant_label="Eng kam ishlangan savollardan tuzilgan test",
    )
    return docx_buffer


def word_native_scan_docx_download_view(request, session_id):
    session = get_object_or_404(WordNativeScanSession, id=session_id)

    docx_buffer = build_scan_results_docx(session)

    response = HttpResponse(
        docx_buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = (
        content_disposition_header(True, filename=scan_results_download_filename(session, "docx"))
    )

    return response


def word_native_scan_excel_download_view(request, session_id):
    session = get_object_or_404(WordNativeScanSession, id=session_id)
    results = get_sorted_scan_results(session)

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = "Individual results"

    headers = [
        "T/R",
        "File name",
        "Variant",
        "Status",
        "Correct",
        "Total",
        "Percent",
        "Wrong questions",
        "Blank questions",
        "Multiple questions",
        "Error",
    ]

    sheet.append(headers)

    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
        cell.alignment = Alignment(horizontal="center")

    for order, result in enumerate(results, start=1):
        sheet.append([
            order,
            " ".join(filter(None, [result.student_first_name, result.student_family_name])) or result.file_name,
            result.detected_variant_number or "",
            result.status,
            result.correct_count,
            result.total_questions,
            result.score_percent,
            ", ".join(map(str, result.wrong_questions)),
            ", ".join(map(str, result.blank_questions)),
            ", ".join(map(str, result.multiple_questions)),
            result.error_message,
        ])

    raw_sheet = workbook.create_sheet("Detected answers")

    raw_headers = [
        "File name",
        "Variant",
        "Question",
        "Detected answer",
        "Correct answer",
        "Is correct",
    ]

    raw_sheet.append(raw_headers)

    for cell in raw_sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
        cell.alignment = Alignment(horizontal="center")

    for result in results:
        if result.status != "ok" or not result.variant:
            continue

        for q in range(1, result.total_questions + 1):
            q_text = str(q)
            detected = get_effective_detected_answers(result).get(q_text, "BLANK")
            correct = result.variant.answer_key.get(q_text, "")

            raw_sheet.append([
                " ".join(filter(None, [result.student_first_name, result.student_family_name])) or result.file_name,
                result.detected_variant_number,
                q,
                detected,
                key_label(correct),
                "YES" if answer_is_correct(detected, correct) else "NO",
            ])

    question_stats_sheet = workbook.create_sheet("Original question stats")

    def append_question_stats_section(sheet, section_title, items):
        sheet.append([section_title])
        title_row = sheet.max_row
        sheet.cell(row=title_row, column=1).font = Font(bold=True)

        headers = [
            "T/R",
            "Bazadagi savol raqami",
            "Savol matni",
            "Jami ishlaganlar soni",
            "To'g'ri ishlaganlar soni",
            "Foizi",
        ]
        sheet.append(headers)

        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="D9EAF7")
            cell.alignment = Alignment(horizontal="center")

        for order, item in enumerate(items, start=1):
            sheet.append([
                order,
                item["base_question_number"],
                item["question_text"],
                item["total"],
                item["correct"],
                item["correct_percent"],
            ])

        sheet.append([])

    most_correct, least_correct, _ = get_original_question_usage_rankings(results)

    append_question_stats_section(
        question_stats_sheet,
        "Eng ko'p to'g'ri ishlangan savol(lar)",
        most_correct,
    )

    append_question_stats_section(
        question_stats_sheet,
        "Eng kam to'g'ri ishlangan savol(lar)",
        least_correct,
    )

    for ws in workbook.worksheets:
        for column_cells in ws.columns:
            max_length = 0
            column_letter = column_cells[0].column_letter

            for cell in column_cells:
                value = str(cell.value) if cell.value is not None else ""
                max_length = max(max_length, len(value))

            ws.column_dimensions[column_letter].width = min(max_length + 3, 45)

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    filename = f"scan_results_{session.id}.xlsx"

    response["Content-Disposition"] = f'attachment; filename="{filename}"'

    return response
