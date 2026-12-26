import base64
import hashlib
import logging
import os
import platform
from pathlib import Path
import posixpath
import shutil
import subprocess
import tempfile
import threading
from functools import lru_cache
import zipfile
from lxml import etree as ET
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pypdf import PdfReader, PdfWriter
from types import SimpleNamespace

from django.conf import settings
from django.core.files.base import ContentFile

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from exams.services.office_queue import one_at_a_time
from exams.services.word_native_pdf_export import (
    questions_only_docx,
    remove_standalone_page_breaks,
    valid_pdf,
    convert_with_windows_word,
    merge_question_pdfs,
    make_print_variant_pdf,
)
from exams.services.download_names import native_test_download_name
from exams.services.print_layout import reflow_wide_answer_tables
from exams.services.print_fit import compact_question_docx
from exams.views import build_answer_sheet_image, build_answer_sheet_pdf
from exams.web_views.word_native import (
    OUTPUT_FONT_NAME,
    OUTPUT_FONT_SIZE_PT,
    add_title,
    build_answer_keys_excel,
    build_answer_keys_docx,
    configure_document,
    native_test_paper_title,
    repair_docx_duplicate_media_bytes,
    set_section_columns,
)


DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# DOCX/XLSX fayllar allaqachon ZIP-format. Qayta compression sekinlashtiradi.
FAST_ZIP_COMPRESSION = zipfile.ZIP_STORED

# Barcha javob varaqalari bitta Word faylga doim chiqariladi, rendering parallel qilinadi.
ANSWER_SHEET_RENDER_WORKERS = min(4, max(1, (os.cpu_count() or 2)))

logger = logging.getLogger(__name__)

# DOCX/XLSX fayllar allaqachon ZIP-format. Qayta compression sekinlashtiradi.
FAST_ZIP_COMPRESSION = zipfile.ZIP_STORED

# Barcha javob varaqalari bitta Word faylga doim chiqariladi, rendering parallel qilinadi.
ANSWER_SHEET_RENDER_WORKERS = min(4, max(1, (os.cpu_count() or 2)))



def safe_zip_name(value, default="file"):
    text = str(value or "").strip()

    if not text:
        return default

    safe = "".join(
        char if char.isalnum() or char in ["-", "_"] else "_"
        for char in text
    )

    return safe or default


def get_variant_id_number(variant):
    student_id_number = getattr(variant, "student_id_number", None)

    if student_id_number:
        return int(student_id_number)

    return int(variant.variant_number or 0)


def get_variant_student_full_name(variant):
    return str(getattr(variant, "student_full_name", "") or "").strip()


def get_variant_label(variant):
    id_number = get_variant_id_number(variant)
    full_name = get_variant_student_full_name(variant)

    parts = [f"Variant {variant.variant_number}", f"ID {id_number:04d}"]

    if full_name:
        parts.append(full_name)

    return " - ".join(parts)


def get_variant_file_name(variant, native_test=None):
    id_number = get_variant_id_number(variant)
    full_name = get_variant_student_full_name(variant)
    suffix = f"variant {variant.variant_number:03d} ID {id_number:04d}"
    if full_name:
        suffix += f" {full_name}"
    return native_test_download_name(native_test or variant.native_test, suffix, "docx")


def set_paragraph_font(paragraph, size_pt=OUTPUT_FONT_SIZE_PT, bold=False):
    for run in paragraph.runs:
        run.font.name = OUTPUT_FONT_NAME
        run.font.size = Pt(size_pt)
        run.bold = bold if bold else run.bold


def add_text_run(paragraph, text, bold=False, size_pt=OUTPUT_FONT_SIZE_PT):
    run = paragraph.add_run(text)
    run.font.name = OUTPUT_FONT_NAME
    run.font.size = Pt(size_pt)
    run.bold = bold
    return run


def extract_base64_from_data_url(data_url):
    if not data_url:
        return None

    text = str(data_url)

    if "," in text:
        text = text.split(",", 1)[1]

    text = text.strip()

    if not text:
        return None

    try:
        return base64.b64decode(text)
    except Exception:
        return None


# ============================================================
# EXACT DOCX MERGE HELPERS
# ============================================================

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

ET.register_namespace("w", W_NS)
ET.register_namespace("r", R_NS)
ET.register_namespace("rel", PKG_REL_NS)
ET.register_namespace("ct", CT_NS)

W_BODY = f"{{{W_NS}}}body"
W_SECTPR = f"{{{W_NS}}}sectPr"
W_P = f"{{{W_NS}}}p"
W_PPR = f"{{{W_NS}}}pPr"
W_R = f"{{{W_NS}}}r"
W_BR = f"{{{W_NS}}}br"
W_TYPE = f"{{{W_NS}}}type"
W_VAL = f"{{{W_NS}}}val"
R_ID = f"{{{R_NS}}}id"
R_EMBED = f"{{{R_NS}}}embed"
R_LINK = f"{{{R_NS}}}link"
REL_TAG = f"{{{PKG_REL_NS}}}Relationship"
OVERRIDE_TAG = f"{{{CT_NS}}}Override"
DEFAULT_TAG = f"{{{CT_NS}}}Default"

DOCX_MAIN_DOCUMENT = "word/document.xml"
DOCX_MAIN_RELS = "word/_rels/document.xml.rels"
DOCX_CONTENT_TYPES = "[Content_Types].xml"


def _read_docx_bytes_from_field(file_field):
    if not file_field:
        return None

    file_field.open("rb")
    try:
        return file_field.read()
    finally:
        file_field.close()



def extract_last_embedded_image_from_docx_bytes(docx_bytes):
    """
    Individual variant DOCX oxirida joylashgan answer sheet rasmni tez ajratib oladi.

    Bu download vaqtida barcha javob varaqalarini qayta PDF/PNG render qilishni
    oldini oladi. Agar rasm topilmasa, caller fallback render qiladi.
    """
    if not docx_bytes:
        return None

    try:
        with zipfile.ZipFile(BytesIO(docx_bytes), "r") as docx_zip:
            if DOCX_MAIN_DOCUMENT not in docx_zip.namelist() or DOCX_MAIN_RELS not in docx_zip.namelist():
                return None

            document_root = _xml_from_zip(docx_zip, DOCX_MAIN_DOCUMENT)
            relationship_ids = []

            for node in document_root.iter():
                rel_id = node.attrib.get(R_EMBED)
                if rel_id:
                    relationship_ids.append(rel_id)

            if not relationship_ids:
                return None

            rels_root = _xml_from_zip(docx_zip, DOCX_MAIN_RELS)
            relationships = {
                rel.attrib.get("Id"): rel
                for rel in rels_root.findall(REL_TAG)
                if rel.attrib.get("Id")
            }

            # add_answer_sheet_image_to_docx varaq oxiriga rasm qo'shadi.
            # Shuning uchun oxirgi embedded image odatda answer sheet bo'ladi.
            for rel_id in reversed(relationship_ids):
                rel = relationships.get(rel_id)
                if rel is None:
                    continue

                rel_type = rel.attrib.get("Type") or ""
                target = rel.attrib.get("Target") or ""

                if "/image" not in rel_type or not target:
                    continue

                archive_path = _relationship_target_to_archive_path("word", target)

                if archive_path in docx_zip.namelist():
                    return docx_zip.read(archive_path)

    except Exception:
        return None

    return None


def _xml_from_zip(zip_file, name):
    return ET.fromstring(zip_file.read(name))


def _xml_to_bytes(element):
    return ET.tostring(element, encoding="utf-8", xml_declaration=True)


def _relationship_id_number(value):
    text = str(value or "")
    if text.startswith("rId") and text[3:].isdigit():
        return int(text[3:])
    return 0


def _next_relationship_id(existing_ids, counter):
    while True:
        counter += 1
        candidate = f"rId{counter}"
        if candidate not in existing_ids:
            existing_ids.add(candidate)
            return candidate, counter


def _normalize_zip_path(path):
    return posixpath.normpath(path).replace("\\", "/")


def _relationship_target_to_archive_path(source_base_dir, target):
    if target.startswith("/"):
        return _normalize_zip_path(target.lstrip("/"))
    return _normalize_zip_path(posixpath.join(source_base_dir, target))


def _archive_path_to_relationship_target(document_base_dir, archive_path):
    return posixpath.relpath(archive_path, document_base_dir).replace("\\", "/")


def _unique_archive_path(existing_paths, preferred_path):
    preferred_path = _normalize_zip_path(preferred_path)
    if preferred_path not in existing_paths:
        existing_paths.add(preferred_path)
        return preferred_path

    folder = posixpath.dirname(preferred_path)
    filename = posixpath.basename(preferred_path)
    stem, ext = os.path.splitext(filename)

    index = 1
    while True:
        candidate = _normalize_zip_path(posixpath.join(folder, f"{stem}_merged_{index}{ext}"))
        if candidate not in existing_paths:
            existing_paths.add(candidate)
            return candidate
        index += 1


def _make_page_break_paragraph():
    paragraph = ET.Element(W_P)
    run = ET.SubElement(paragraph, W_R)
    br = ET.SubElement(run, W_BR)
    br.set(W_TYPE, "page")
    return paragraph


def _make_section_break_paragraph(section_properties, next_page=True):
    paragraph = ET.Element(W_P)
    paragraph_properties = ET.SubElement(paragraph, W_PPR)
    section_copy = deepcopy(section_properties)

    if next_page:
        # Force a clean page boundary between merged variant files.
        existing_type = section_copy.find(W_TYPE)
        if existing_type is None:
            existing_type = ET.Element(W_TYPE)
            section_copy.insert(0, existing_type)
        # Variantlar orasida to‘liq sahifa chegarasi saqlanadi.
        existing_type.set(W_VAL, "oddPage")

    paragraph_properties.append(section_copy)
    return paragraph


def _body_final_section_properties(body):
    children = list(body)
    if children and children[-1].tag == W_SECTPR:
        return children[-1]
    return None


def _remove_final_section_properties(body):
    sect_pr = _body_final_section_properties(body)
    if sect_pr is not None:
        body.remove(sect_pr)
    return sect_pr


def _replace_relationship_ids_in_tree(element, relationship_id_map):
    if not relationship_id_map:
        return

    for node in element.iter():
        for attr_name in [R_ID, R_EMBED, R_LINK]:
            attr_value = node.attrib.get(attr_name)
            if attr_value in relationship_id_map:
                node.set(attr_name, relationship_id_map[attr_value])


def _collect_relationship_ids_in_tree(element):
    relationship_ids = set()

    for node in element.iter():
        for attr_name in [R_ID, R_EMBED, R_LINK]:
            attr_value = node.attrib.get(attr_name)
            if attr_value:
                relationship_ids.add(attr_value)

    return relationship_ids


def _copy_relationships_and_parts(
    source_zip,
    source_rels_root,
    target_rels_root,
    existing_paths,
    existing_relationship_ids,
    relationship_counter,
    source_index,
    used_relationship_ids,
):
    relationship_id_map = {}
    copied_parts = {}
    document_base_dir = "word"

    for rel in list(source_rels_root):
        old_id = rel.attrib.get("Id")
        rel_type = rel.attrib.get("Type")
        target = rel.attrib.get("Target")
        target_mode = rel.attrib.get("TargetMode")

        if not old_id or not target:
            continue

        # Only relationships referenced by source document.xml body are copied.
        # This avoids duplicate styles/settings/numbering relationships in the merged DOCX.
        if old_id not in used_relationship_ids:
            continue

        new_id, relationship_counter = _next_relationship_id(existing_relationship_ids, relationship_counter)
        relationship_id_map[old_id] = new_id

        new_rel = ET.Element(REL_TAG)
        for key, value in rel.attrib.items():
            new_rel.set(key, value)
        new_rel.set("Id", new_id)

        # External hyperlinks are relationships only; there is no internal part to copy.
        if target_mode == "External":
            target_rels_root.append(new_rel)
            continue

        source_archive_path = _relationship_target_to_archive_path(document_base_dir, target)

        if source_archive_path in source_zip.namelist():
            if source_archive_path in copied_parts:
                target_archive_path = copied_parts[source_archive_path]
            else:
                folder = posixpath.dirname(source_archive_path)
                filename = posixpath.basename(source_archive_path)
                stem, ext = os.path.splitext(filename)

                # Keep assets grouped in their original folder but guarantee unique names.
                preferred = posixpath.join(folder, f"merged_{source_index}_{stem}{ext}")
                target_archive_path = _unique_archive_path(existing_paths, preferred)
                copied_parts[source_archive_path] = target_archive_path

            new_rel.set("Target", _archive_path_to_relationship_target(document_base_dir, target_archive_path))

        target_rels_root.append(new_rel)

    return relationship_id_map, copied_parts, relationship_counter


def _copy_content_type_defaults_and_overrides(base_ct_root, source_ct_root, copied_parts):
    existing_defaults = {
        item.attrib.get("Extension")
        for item in base_ct_root.findall(DEFAULT_TAG)
        if item.attrib.get("Extension")
    }
    existing_overrides = {
        item.attrib.get("PartName")
        for item in base_ct_root.findall(OVERRIDE_TAG)
        if item.attrib.get("PartName")
    }

    source_defaults = {
        item.attrib.get("Extension"): item.attrib.get("ContentType")
        for item in source_ct_root.findall(DEFAULT_TAG)
        if item.attrib.get("Extension") and item.attrib.get("ContentType")
    }

    for source_path, target_path in copied_parts.items():
        extension = os.path.splitext(target_path)[1].lstrip(".").lower()

        if extension and extension not in existing_defaults and extension in source_defaults:
            default = ET.Element(DEFAULT_TAG)
            default.set("Extension", extension)
            default.set("ContentType", source_defaults[extension])
            base_ct_root.append(default)
            existing_defaults.add(extension)

    source_overrides = {
        item.attrib.get("PartName"): item.attrib.get("ContentType")
        for item in source_ct_root.findall(OVERRIDE_TAG)
        if item.attrib.get("PartName") and item.attrib.get("ContentType")
    }

    for source_path, target_path in copied_parts.items():
        source_part_name = "/" + source_path
        target_part_name = "/" + target_path

        if target_part_name in existing_overrides:
            continue

        content_type = source_overrides.get(source_part_name)
        if content_type:
            override = ET.Element(OVERRIDE_TAG)
            override.set("PartName", target_part_name)
            override.set("ContentType", content_type)
            base_ct_root.append(override)
            existing_overrides.add(target_part_name)


def _copy_zip_info(source_info, new_filename=None):
    target_info = zipfile.ZipInfo(new_filename or source_info.filename, source_info.date_time)
    target_info.compress_type = zipfile.ZIP_DEFLATED
    target_info.comment = source_info.comment
    target_info.extra = source_info.extra
    target_info.internal_attr = source_info.internal_attr
    target_info.external_attr = source_info.external_attr
    return target_info


def _append_page_padding(body, pages_used, pages_per_variant):
    if pages_used is None or pages_per_variant is None:
        return
    try:
        blank_pages = max(0, int(pages_per_variant) - int(pages_used))
    except (TypeError, ValueError):
        return
    for _ in range(blank_pages):
        body.append(_make_page_break_paragraph())


def merge_docx_files_preserving_ooxml(docx_bytes_list, page_counts=None, pages_per_variant=4):
    """
    Bir nechta alohida variant DOCX fayllarini bitta DOCXga birlashtiradi.

    Nega kerak:
    python-docx orqali answer_rows dan qayta qurilgan "barcha_savollar" faylida
    OMML formulalar, darajalar, kasrlar va ayrim rasmlar yo'qoladi. Bu funksiya esa
    alohida yaratilgan DOCXlarning OOXML body qismini, relationshiplarini va media
    fayllarini ko'chirib, ko'rinishni maksimal saqlaydi.
    """
    docx_bytes_list = [item for item in docx_bytes_list if item]

    if not docx_bytes_list:
        document = Document()
        paragraph = document.add_paragraph()
        add_text_run(paragraph, "Variantlar topilmadi.", bold=True)
        output = BytesIO()
        document.save(output)
        output.seek(0)
        return output

    page_counts = list(page_counts or [])
    if len(docx_bytes_list) == 1 and not page_counts:
        output = BytesIO(docx_bytes_list[0])
        output.seek(0)
        return output

    base_bytes = docx_bytes_list[0]
    source_bytes_list = docx_bytes_list[1:]

    with zipfile.ZipFile(BytesIO(base_bytes), "r") as base_zip:
        base_document_root = _xml_from_zip(base_zip, DOCX_MAIN_DOCUMENT)
        base_body = base_document_root.find(W_BODY)
        base_rels_root = _xml_from_zip(base_zip, DOCX_MAIN_RELS)
        base_ct_root = _xml_from_zip(base_zip, DOCX_CONTENT_TYPES)

        existing_paths = set(base_zip.namelist())
        existing_relationship_ids = {
            rel.attrib.get("Id")
            for rel in base_rels_root.findall(REL_TAG)
            if rel.attrib.get("Id")
        }
        relationship_counter = max((_relationship_id_number(item) for item in existing_relationship_ids), default=0)

        # Bir variant 4 sahifadan qisqa bo‘lsa, keyingi variantdan oldin bo‘sh sahifalar qo‘shiladi.
        first_final_sect = _remove_final_section_properties(base_body)
        final_section_properties = None
        _append_page_padding(base_body, page_counts[0] if page_counts else None, pages_per_variant)
        if len(docx_bytes_list) == 1:
            final_section_properties = first_final_sect
        elif first_final_sect is not None:
            base_body.append(_make_section_break_paragraph(first_final_sect, next_page=True))
        else:
            base_body.append(_make_page_break_paragraph())

        additional_binary_parts = {}

        for source_index, source_bytes in enumerate(source_bytes_list, start=2):
            is_last_source = source_index == len(docx_bytes_list)

            with zipfile.ZipFile(BytesIO(source_bytes), "r") as source_zip:
                source_document_root = _xml_from_zip(source_zip, DOCX_MAIN_DOCUMENT)
                source_body = source_document_root.find(W_BODY)
                source_rels_root = _xml_from_zip(source_zip, DOCX_MAIN_RELS)
                source_ct_root = _xml_from_zip(source_zip, DOCX_CONTENT_TYPES)

                used_relationship_ids = _collect_relationship_ids_in_tree(source_body)

                relationship_id_map, copied_parts, relationship_counter = _copy_relationships_and_parts(
                    source_zip=source_zip,
                    source_rels_root=source_rels_root,
                    target_rels_root=base_rels_root,
                    existing_paths=existing_paths,
                    existing_relationship_ids=existing_relationship_ids,
                    relationship_counter=relationship_counter,
                    source_index=source_index,
                    used_relationship_ids=used_relationship_ids,
                )

                for source_path, target_path in copied_parts.items():
                    additional_binary_parts[target_path] = source_zip.read(source_path)

                _copy_content_type_defaults_and_overrides(
                    base_ct_root=base_ct_root,
                    source_ct_root=source_ct_root,
                    copied_parts=copied_parts,
                )

                source_final_sect = _remove_final_section_properties(source_body)
                if source_final_sect is not None:
                    _replace_relationship_ids_in_tree(source_final_sect, relationship_id_map)

                for child in list(source_body):
                    child_copy = deepcopy(child)
                    _replace_relationship_ids_in_tree(child_copy, relationship_id_map)
                    base_body.append(child_copy)

                if source_final_sect is not None:
                    if is_last_source:
                        _append_page_padding(
                            base_body,
                            page_counts[source_index - 1] if len(page_counts) >= source_index else None,
                            pages_per_variant,
                        )
                        final_section_properties = deepcopy(source_final_sect)
                    else:
                        _append_page_padding(
                            base_body,
                            page_counts[source_index - 1] if len(page_counts) >= source_index else None,
                            pages_per_variant,
                        )
                        base_body.append(_make_section_break_paragraph(source_final_sect, next_page=True))
                elif not is_last_source:
                    base_body.append(_make_page_break_paragraph())

        if final_section_properties is not None:
            base_body.append(final_section_properties)

        # Drawing IDs must be unique across the combined document. lxml also
        # retains declarations referenced by mc:Ignorable (w14/wp14), which
        # ElementTree discarded and caused Word to report a damaged file.
        for drawing_id, node in enumerate(base_document_root.iter(
            "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr"
        ), 1):
            node.set("id", str(drawing_id))

        output = BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as merged_zip:
            replacement_files = {
                DOCX_MAIN_DOCUMENT: _xml_to_bytes(base_document_root),
                DOCX_MAIN_RELS: _xml_to_bytes(base_rels_root),
                DOCX_CONTENT_TYPES: _xml_to_bytes(base_ct_root),
            }

            for info in base_zip.infolist():
                if info.filename in replacement_files:
                    merged_zip.writestr(_copy_zip_info(info), replacement_files[info.filename])
                else:
                    merged_zip.writestr(_copy_zip_info(info), base_zip.read(info.filename))

            for archive_path, data in additional_binary_parts.items():
                merged_zip.writestr(archive_path, data)

        output.seek(0)
        return output


def build_exact_combined_variants_docx(native_test):
    """
    DBda saqlangan alohida variant DOCX fayllarini aynan o'zidan merge qiladi.
    Bu answer_rows dan qayta render qilmaydi, shuning uchun formula/rasm/kasrlar saqlanadi.
    """
    variant_docx_bytes = []

    for variant in native_test.variants.all().order_by("variant_number"):
        docx_bytes = _read_docx_bytes_from_field(variant.docx_file)
        if docx_bytes:
            variant_docx_bytes.append(docx_bytes)

    return merge_docx_files_preserving_ooxml(variant_docx_bytes)


def add_content_images(document, content, width_cm=6.2):
    images = content.get("images") or []

    for image in images:
        data_url = image.get("data_url") or image.get("src") or ""
        image_bytes = extract_base64_from_data_url(data_url)

        if not image_bytes:
            continue

        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.paragraph_format.space_after = Pt(2)

        try:
            paragraph.add_run().add_picture(BytesIO(image_bytes), width=Cm(width_cm))
        except Exception:
            continue


def add_content_block(
    document,
    content,
    prefix_text="",
    prefix_bold=False,
    image_width_cm=6.2,
    space_after_pt=2,
):
    text = str((content or {}).get("text") or "").strip()

    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after_pt)

    if prefix_text:
        add_text_run(paragraph, prefix_text, bold=prefix_bold)

    if text:
        add_text_run(paragraph, text, bold=False)

    if not text and not prefix_text:
        add_text_run(paragraph, " ")

    add_content_images(document, content or {}, width_cm=image_width_cm)


def add_variant_header(document, native_test, variant, is_first=False):
    if not is_first:
        section = document.add_section(WD_SECTION.NEW_PAGE)
        section.top_margin = Cm(1.2)
        section.bottom_margin = Cm(1.2)
        section.left_margin = Cm(1.4)
        section.right_margin = Cm(1.4)
        set_section_columns(section, 1)

    add_title(
        document,
        native_test_paper_title(native_test),
        variant.variant_number,
        variant_label=get_variant_label(variant),
    )

    section = document.add_section(WD_SECTION.CONTINUOUS)
    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)
    set_section_columns(section, 2, space_twips="720")


def add_question_from_answer_row(document, row):
    question_number = row.get("question_number") or ""
    question_content = row.get("question_content") or {}

    add_content_block(
        document=document,
        content=question_content,
        prefix_text=f"{question_number}. ",
        prefix_bold=True,
        image_width_cm=6.2,
        space_after_pt=2,
    )

    for option in row.get("options") or []:
        label = option.get("label") or option.get("new_label") or ""
        option_content = option.get("content") or {}

        add_content_block(
            document=document,
            content=option_content,
            prefix_text=f"{label}) ",
            prefix_bold=False,
            image_width_cm=5.5,
            space_after_pt=1,
        )

    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)


def build_combined_questions_docx(native_test):
    document = Document()
    configure_document(document)

    variants = list(native_test.variants.all().order_by("variant_number"))

    if not variants:
        paragraph = document.add_paragraph()
        add_text_run(paragraph, "Variantlar topilmadi.", bold=True)
    else:
        for index, variant in enumerate(variants):
            add_variant_header(
                document=document,
                native_test=native_test,
                variant=variant,
                is_first=index == 0,
            )

            answer_rows = variant.answer_rows or []
            if not answer_rows:
                paragraph = document.add_paragraph()
                add_text_run(paragraph, "Bu variant uchun savollar topilmadi.")
            else:
                for row in answer_rows:
                    add_question_from_answer_row(document, row)

    output = BytesIO()
    document.save(output)

    fixed_docx_bytes = repair_docx_duplicate_media_bytes(output.getvalue())
    output = BytesIO(fixed_docx_bytes)
    output.seek(0)

    return output


def render_answer_sheet_image_job(job):
    fake_variant = SimpleNamespace(variant_number=job["variant_number"])

    image_buffer = build_answer_sheet_image(
        variant=fake_variant,
        question_count=job["question_count"],
        id_number=job["id_number"],
        student_full_name=job["student_full_name"],
    )

    return {
        "variant_number": job["variant_number"],
        "image_bytes": image_buffer.getvalue(),
    }


def add_answer_sheet_page_from_bytes(document, image_bytes, is_first=False):
    if is_first:
        section = document.sections[0]
    else:
        section = document.add_section(WD_SECTION.NEW_PAGE)

    section.top_margin = Cm(0.5)
    section.bottom_margin = Cm(0.5)
    section.left_margin = Cm(0.5)
    section.right_margin = Cm(0.5)
    set_section_columns(section, 1)

    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.add_run().add_picture(BytesIO(image_bytes), width=Cm(19.0))


def add_answer_sheet_page(document, variant, question_count, is_first=False):
    rendered = render_answer_sheet_image_job({
        "variant_number": variant.variant_number,
        "question_count": question_count,
        "id_number": get_variant_id_number(variant),
        "student_full_name": get_variant_student_full_name(variant),
    })

    add_answer_sheet_page_from_bytes(
        document=document,
        image_bytes=rendered["image_bytes"],
        is_first=is_first,
    )


def build_combined_answer_sheets_docx(native_test, variant_docx_bytes_by_number=None):
    """
    Barcha javob varaqalarini bitta Word faylga jamlaydi.

    Real speed fix:
    - avval individual variant DOCX ichidan oxirgi embedded image olinadi;
    - bu odatda answer sheet rasmi;
    - shunda 60 ta varaqni download vaqtida qayta render qilish shart bo'lmaydi;
    - topilmagan variantlar uchun fallback rendering ishlaydi.
    """
    document = Document()
    configure_document(document)

    variants = list(native_test.variants.all().order_by("variant_number"))
    variant_docx_bytes_by_number = variant_docx_bytes_by_number or {}

    if not variants:
        paragraph = document.add_paragraph()
        add_text_run(paragraph, "Javob varaqalari topilmadi.", bold=True)
    else:
        rendered_items = []
        fallback_jobs = []

        for variant in variants:
            docx_bytes = variant_docx_bytes_by_number.get(variant.variant_number)
            image_bytes = extract_last_embedded_image_from_docx_bytes(docx_bytes)

            if image_bytes:
                rendered_items.append({
                    "variant_number": variant.variant_number,
                    "image_bytes": image_bytes,
                })
            else:
                fallback_jobs.append({
                    "variant_number": variant.variant_number,
                    "question_count": native_test.question_count or len(variant.answer_rows or []),
                    "id_number": get_variant_id_number(variant),
                    "student_full_name": get_variant_student_full_name(variant),
                })

        if fallback_jobs:
            try:
                with ThreadPoolExecutor(max_workers=ANSWER_SHEET_RENDER_WORKERS) as executor:
                    rendered_items.extend(list(executor.map(render_answer_sheet_image_job, fallback_jobs)))
            except Exception:
                rendered_items.extend([render_answer_sheet_image_job(job) for job in fallback_jobs])

        rendered_items.sort(key=lambda item: item["variant_number"])

        for index, item in enumerate(rendered_items):
            add_answer_sheet_page_from_bytes(
                document=document,
                image_bytes=item["image_bytes"],
                is_first=index == 0,
            )

    output = BytesIO()
    document.save(output)
    output.seek(0)

    return output


def get_variant_pdf_file_name(variant, native_test=None):
    return get_variant_file_name(variant, native_test).rsplit(".", 1)[0] + ".pdf"

def write_zip_folder_entry(zip_file, folder_name):
    folder_name = folder_name.rstrip("/") + "/"
    info = zipfile.ZipInfo(folder_name)
    # Mark as directory for Windows Explorer and other unzip tools.
    info.external_attr = 0o40775 << 16
    zip_file.writestr(info, b"")



def _find_soffice_executable():
    candidates = [
        os.environ.get("LIBREOFFICE_PATH"),
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]

    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            return candidate

    return None


def _convert_docx_paths_with_libreoffice(docx_paths, output_dir):
    soffice = _find_soffice_executable()
    if not soffice:
        return False, "LibreOffice/soffice topilmadi"

    if not docx_paths:
        return True, ""

    from exams.services.libreoffice_math import prepare
    # 1 CPU'da ham ikki dastur birga bittasidan 20 foizcha tez, ko'proq CPU'da farq kattaroq.
    count = 2 if len(docx_paths) >= 8 and (os.cpu_count() or 1) > 1 else 1

    def convert(index):
        profile = Path(output_dir).parent / f"libreoffice_profile_{index}"
        paths = prepared_paths[index::count]
        return subprocess.run(
            [soffice, f"-env:UserInstallation={profile.resolve().as_uri()}", "--headless", "--convert-to", "pdf",
             "--outdir", output_dir, *paths],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=max(300, 20 * len(paths)),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)

    try:
        with one_at_a_time(), tempfile.TemporaryDirectory(prefix="libreoffice_") as prepared, \
                ThreadPoolExecutor(count) as pool:
            prepared_paths = prepare(docx_paths, prepared)
            results = list(pool.map(convert, range(count)))
    except Exception as exc:
        return False, str(exc)

    for result in results:
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="ignore")
            stdout = result.stdout.decode("utf-8", errors="ignore")
            return False, (stderr or stdout or f"LibreOffice returncode={result.returncode}")

    return True, ""


def _convert_docx_paths_with_word_com(docx_paths, output_dir):
    if platform.system().lower() != "windows":
        return False, "Microsoft Word COM faqat Windowsda ishlaydi"

    try:
        import pythoncom  # type: ignore
    except Exception as exc:
        return False, f"pythoncom topilmadi: {exc}"

    word = None
    com_initialized = False

    try:
        # Django/ThreadPool threadlarida COM albatta shu thread ichida initialize bo'lishi kerak.
        try:
            pythoncom.CoInitializeEx(pythoncom.COINIT_APARTMENTTHREADED)
        except Exception:
            pythoncom.CoInitialize()
        com_initialized = True

        import win32com.client  # type: ignore

        word = win32com.client.DispatchEx("Word.Application")

        word.Visible = False
        word.DisplayAlerts = 0
        word.AutomationSecurity = 3

        for docx_path in docx_paths:
            pdf_name = os.path.splitext(os.path.basename(docx_path))[0] + ".pdf"
            pdf_path = os.path.abspath(os.path.join(output_dir, pdf_name))
            abs_docx_path = os.path.abspath(docx_path)
            doc = None

            try:
                doc = word.Documents.Open(
                    abs_docx_path,
                    ConfirmConversions=False,
                    ReadOnly=True,
                    AddToRecentFiles=False,
                    Visible=False,
                )

                try:
                    doc.ExportAsFixedFormat(
                        OutputFileName=pdf_path,
                        ExportFormat=17,
                        OpenAfterExport=False,
                        OptimizeFor=0,
                        Range=0,
                        Item=0,
                        IncludeDocProps=True,
                        KeepIRM=True,
                        CreateBookmarks=1,
                        DocStructureTags=True,
                        BitmapMissingFonts=True,
                        UseISO19005_1=False,
                    )
                except Exception:
                    # Ayrim Word versiyalarida ExportAsFixedFormat parametrlar bilan xato beradi.
                    doc.SaveAs2(pdf_path, FileFormat=17)
            finally:
                if doc is not None:
                    try:
                        doc.Close(False)
                    except Exception:
                        pass

        return True, ""
    except Exception as exc:
        return False, str(exc)
    finally:
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass

        if com_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _read_pdf_for_docx_path(docx_path, output_dir):
    pdf_path = os.path.join(
        output_dir,
        os.path.splitext(os.path.basename(docx_path))[0] + ".pdf",
    )

    if os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0:
        with open(pdf_path, "rb") as input_file:
            return input_file.read()

    return None


def _convert_docx_paths_with_docx2pdf(input_dir, output_dir):
    try:
        from docx2pdf import convert as docx2pdf_convert  # type: ignore
        docx2pdf_convert(input_dir, output_dir)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def convert_docx_items_to_pdf_bytes(items):
    """Batch conversion with verified output and diagnostics on missing PDFs."""
    pdf_map, diagnostics = {}, []
    if not items:
        return pdf_map, ""
    with tempfile.TemporaryDirectory(prefix="word_native_pdf_", ignore_cleanup_errors=True) as temp_dir:
        output_dir = os.path.join(temp_dir, "pdf")
        os.makedirs(output_dir, exist_ok=True)
        paths = {}
        for index, item in enumerate(items, 1):
            path = os.path.join(temp_dir, f"item_{index:04d}.docx")
            with open(path, "wb") as file:
                file.write(item["docx_bytes"])
            paths[item["key"]] = path
        converters = []
        if platform.system().lower() == "windows":
            converters.extend([("Microsoft Word", _convert_docx_paths_with_word_com),
                               ("Microsoft Word / PowerShell", convert_with_windows_word)])
        converters.append(("LibreOffice", _convert_docx_paths_with_libreoffice))
        for name, converter in converters:
            missing = [item for item in items if item["key"] not in pdf_map]
            if not missing:
                break
            ok, message = converter([paths[item["key"]] for item in missing], output_dir)
            for item in missing:
                data = _read_pdf_for_docx_path(paths[item["key"]], output_dir)
                if valid_pdf(data):
                    pdf_map[item["key"]] = data
            if not ok or any(item["key"] not in pdf_map for item in missing):
                diagnostics.append(f"{name}: {message or 'PDF fayl hosil bo‘lmadi'}")

        # Konvertatsiya yakunlangach vaqtinchalik Word nusxalarini alohida
        # o'chiramiz. Windowsda Word faylni qisqa muddat ushlab tursa ham ZIP
        # javobini qaytarish to'xtab qolmasligi uchun oxirgi tozalash himoyalangan.
        for source_path in paths.values():
            try:
                if os.path.isdir(source_path):
                    shutil.rmtree(source_path, ignore_errors=True)
                elif os.path.exists(source_path):
                    os.remove(source_path)
            except OSError:
                pass
    return pdf_map, "; ".join(diagnostics)


def build_combined_answer_sheets_pdf(native_test, variant_docx_bytes_by_number=None):
    """
    Barcha javob varaqalarini bitta PDF faylga jamlaydi.
    Word ichiga qo'shilmaydi.
    """
    variants = list(native_test.variants.all().order_by("variant_number"))
    jobs = []
    rendered_items = []
    saved_documents = variant_docx_bytes_by_number or {}

    for variant in variants:
        original = saved_documents.get(variant.variant_number)
        # Only reuse a last image after recognizing the generated sheet section;
        # an ordinary illustration at the end of a question is not a title sheet.
        if original and questions_only_docx(original) != original:
            image_bytes = extract_last_embedded_image_from_docx_bytes(original)
            if image_bytes:
                rendered_items.append({"variant_number": variant.variant_number,
                                       "image_bytes": image_bytes})
                continue
        jobs.append({
            "variant_number": variant.variant_number,
            "question_count": native_test.question_count or len(variant.answer_rows or []),
            "id_number": get_variant_id_number(variant),
            "student_full_name": get_variant_student_full_name(variant),
        })

    if jobs:
        try:
            with ThreadPoolExecutor(max_workers=ANSWER_SHEET_RENDER_WORKERS) as executor:
                new_items = list(executor.map(render_answer_sheet_image_job, jobs))
        except Exception:
            new_items = [render_answer_sheet_image_job(job) for job in jobs]
        rendered_items.extend(new_items)

    rendered_items.sort(key=lambda item: item["variant_number"])

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    page_width, page_height = A4

    for item in rendered_items:
        image_reader = ImageReader(BytesIO(item["image_bytes"]))
        pdf.drawImage(
            image_reader,
            0,
            0,
            width=page_width,
            height=page_height,
            preserveAspectRatio=True,
            anchor="c",
        )
        pdf.showPage()

    pdf.save()
    output.seek(0)
    return output


class QuestionsTooLong(ValueError):
    """Ayrim variantlar ikki betga sig'madi. parts: hamma savoli bor uzunroq PDF'lar."""

    def __init__(self, numbers, parts=None):
        super().__init__(
            f"{', '.join(map(str, numbers))}-variant savollari shrift va hoshiyalar ixchamlanganda ham ikki betga sig‘madi. "
            "Savollar yo‘qotilmasligi uchun yuklash to‘xtatildi. “Barcha savollarni titulsiz PDF yuklash” orqali to‘liq oling."
        )
        self.parts = parts or {}


def prepare_print_question_parts(question_pdf_keys, pdf_map, pdf_items):
    """Fit only overflowing variants. Never drop question pages."""
    sources = {item["key"]: item["docx_bytes"] for item in pdf_items}
    parts = {}
    overflow = {}
    for number, key, has_sheet in question_pdf_keys:
        data = pdf_map.get(key)
        if data is None:  # asl holida sig'masligi boshqa variantlardan ma'lum
            overflow[key] = number
            continue
        reader = PdfReader(BytesIO(data))
        if has_sheet:
            if len(reader.pages) < 2:
                raise ValueError(f"{number}-variant javob varaqasini ajratib bo‘lmadi.")
            writer = PdfWriter()
            try:
                for page in reader.pages[:-1]:
                    writer.add_page(page)
                output = BytesIO()
                writer.write(output)
                data = output.getvalue()
            finally:
                writer.close()
        if len(PdfReader(BytesIO(data)).pages) > 2:
            overflow[key] = number
        parts[number] = data

    # Convert overflowing copies together, keeping the normal layout untouched.
    # Avval faqat bo'sh qatorlar qisqaradi, keyin shrift: 10 pt dan kichik bo'lmaydi.
    for font_pt in (12, 11, 10):
        if not overflow:
            break
        def compact(keys):
            return convert_docx_items_to_pdf_bytes([{"key": key, "docx_bytes": compact_question_docx(
                questions_only_docx(sources[key]), font_pt)} for key in keys])[0]

        keys, fitted = list(overflow), {}
        if font_pt > 10 and len(keys) > 4:
            # Variantlar deyarli bir xil uzunlikda: ikkitasi ham sig'masa, qolganlariga vaqt ketmaydi.
            fitted = compact(keys[:2])
            if all(valid_pdf(fitted.get(key)) and len(PdfReader(BytesIO(fitted[key])).pages) > 2 for key in keys[:2]):
                continue
            keys = keys[2:]
        fitted.update(compact(keys))
        for key, number in list(overflow.items()):
            data = fitted.get(key)
            if not valid_pdf(data):
                continue
            if len(PdfReader(BytesIO(data)).pages) <= 2:
                parts[number] = data
                del overflow[key]
            elif number not in parts or len(PdfReader(BytesIO(data)).pages) < len(PdfReader(BytesIO(parts[number])).pages):
                parts[number] = data
    failed = [str(number) for number, _, _ in question_pdf_keys if number not in parts]
    if failed:
        raise ValueError(f"{', '.join(failed)}-variant savollari PDFga aylantirilmadi. Birozdan keyin qayta urinib ko‘ring.")
    if overflow:
        raise QuestionsTooLong(list(overflow.values()), parts)
    return [(number, parts[number]) for number, _, _ in question_pdf_keys]


def merge_print_variant_pdfs(native_test, question_parts, variants):
    """Keep each variant on two duplex A4 sheets in the combined download."""
    by_number = {variant.variant_number: variant for variant in variants}
    parts = []
    for number, questions in question_parts:
        variant = by_number[number]
        sheet = build_answer_sheet_pdf(
            variant=variant,
            question_count=native_test.question_count or len(variant.answer_rows or []),
            id_number=get_variant_id_number(variant),
            student_full_name=get_variant_student_full_name(variant),
        )
        parts.append((number, make_print_variant_pdf(questions, sheet.getvalue(), number)))
    return merge_question_pdfs(parts)


@lru_cache(maxsize=512)
def _questions_pdf_lock(test_id):
    return threading.Lock()


def build_combined_questions_pdf_from_saved_variants(native_test, *, include_title=True):
    """Titulsiz faylda ikki betdan uzun variantlar ham to'liq qoladi."""
    with _questions_pdf_lock(native_test.pk):
        return _build_combined_questions_pdf(native_test, include_title=include_title)


def _read_cache(path):
    """Tayyor fayl yoki None. O'qilgan fayl yangilanadi: joy yetmasa, eng uzoq ishlatilmagani o'chadi."""
    try:
        with open(path, "rb") as cached_file:
            data = cached_file.read()
        os.utime(path)
        return data
    except OSError:
        return None


def _write_pdf_cache(path, data):
    """Kesh faylini to‘liq yozilgandan keyingina almashtiradi."""
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=os.path.dirname(path),
                                         suffix=".tmp", delete=False) as target:
            temp_path = target.name
            target.write(data)
        os.replace(temp_path, path)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


def _build_combined_questions_pdf(native_test, *, include_title=True):
    """Return a cached questions PDF, building it only when a variant changes."""
    variants = list(native_test.variants.all().order_by("variant_number"))
    if not variants:
        raise ValueError("PDF yaratish uchun saqlangan variantlar topilmadi.")

    variant_files = []
    fingerprint = hashlib.sha256(b"duplex-uniform-font-v7")
    fingerprint.update(str(native_test.question_count).encode("utf-8"))
    for variant in variants:
        field = variant.docx_file
        if not field:
            raise ValueError(f"{variant.variant_number}-variant Word fayli topilmadi.")
        fingerprint.update(str(variant.pk).encode("ascii"))
        fingerprint.update(str((variant.variant_number, get_variant_id_number(variant),
                                get_variant_student_full_name(variant), field.name)).encode("utf-8"))
        data = _read_docx_bytes_from_field(field)
        if not data:
            raise ValueError(f"{variant.variant_number}-variant Word fayli topilmadi.")
        # Vaqti emas, mazmuni: Telegramdan qaytarilgan fayl uchun tayyor PDF yaroqli qoladi.
        fingerprint.update(_docx_digest(data))
        variant_files.append((variant, data))

    cache_root = os.path.join(settings.MEDIA_ROOT, "word_native", "cache", "questions_pdf")
    os.makedirs(cache_root, exist_ok=True)
    signature = fingerprint.hexdigest()[:24]
    cache_prefix = f"test_{native_test.pk}_" if include_title else f"questions_only_{native_test.pk}_"
    cache_path = os.path.join(cache_root, f"{cache_prefix}{signature}.pdf")
    cached = _read_cache(cache_path)
    if cached:
        return cached

    question_pdf_parts = _question_parts(native_test, variant_files, allow_long=not include_title)
    pdf_bytes = (merge_print_variant_pdfs(native_test, question_pdf_parts, variants)
                 if include_title else merge_question_pdfs(question_pdf_parts))
    _write_pdf_cache(cache_path, pdf_bytes)

    # Remove stale exports for this test after the replacement is safely saved.
    for filename in os.listdir(cache_root):
        if filename.startswith(cache_prefix) and filename.endswith(".pdf") and filename != os.path.basename(cache_path):
            try:
                os.remove(os.path.join(cache_root, filename))
            except OSError:
                logger.warning("Eski savollar PDF keshi o‘chirilmadi: %s", filename)
    return pdf_bytes


def _question_parts(native_test, variant_files, *, allow_long=False):
    """Har variantning savollar PDF'i: [(raqam, pdf)]. Tayyorlari keshdan olinadi."""
    cache_root = os.path.join(settings.MEDIA_ROOT, "word_native", "cache", "questions_pdf")
    # Har bir variantning savol PDFini alohida keshlaymiz. Bitta variant
    # o‘zgarsa, qolganlarini Word orqali qayta aylantirish shart emas.
    parts_root = os.path.join(cache_root, f"test_{native_test.pk}_parts")
    os.makedirs(parts_root, exist_ok=True)
    parts = {}
    pending = []
    part_paths = {}
    long_parts = {}
    for variant, docx_bytes in variant_files:
        # Word paketi qayta yozilganda ZIP vaqtlari o‘zgarishi mumkin.
        # Kesh kaliti saqlangan asl fayldan olinadi.
        digest = hashlib.sha256(b"questions-source-fit-v3" + _docx_digest(docx_bytes)).hexdigest()
        number = variant.variant_number
        part_path = os.path.join(parts_root, digest + ".pdf")
        cached = _read_cache(part_path)
        if cached and valid_pdf(cached) and len(PdfReader(BytesIO(cached)).pages) <= 2:
            parts[number] = cached
            continue
        # Sig'masligi oldin aniqlangan variant uchun Word qayta ishga tushmaydi.
        cached = _read_cache(part_path + ".long")
        if cached and valid_pdf(cached):
            long_parts[number] = cached
            continue
        docx_bytes = reflow_wide_answer_tables(remove_standalone_page_breaks(docx_bytes))
        questions_docx = questions_only_docx(docx_bytes)
        key = f"variant_{number}"
        pending.append({"key": key, "filename": get_variant_file_name(variant, native_test),
                        "docx_bytes": questions_docx})
        part_paths[key] = part_path

    if pending:
        probe = pending[:2] if len(pending) > 4 else pending
        pdf_map, diagnostics = convert_docx_items_to_pdf_bytes(probe)
        # Ikkitasi ham ikki betga sig'masa, qolganlari ham sig'maydi: ular darrov ixchamlangan holda tayyorlanadi.
        too_long = len(probe) < len(pending) and all(
            valid_pdf(pdf_map.get(item["key"])) and len(PdfReader(BytesIO(pdf_map[item["key"]])).pages) > 2 for item in probe)
        if len(probe) < len(pending) and not too_long:
            rest, more = convert_docx_items_to_pdf_bytes(pending[2:])
            pdf_map.update(rest)
            diagnostics = "; ".join(filter(None, (diagnostics, more)))
        keys = [(int(item["key"].split("_")[-1]), item["key"], False) for item in pending]
        missing = [str(number) for number, key, _ in keys
                   if not valid_pdf(pdf_map.get(key)) and not (too_long and key not in pdf_map)]
        if missing:
            raise ValueError(
                f"{', '.join(missing)}-variant savollari PDFga aylantirilmadi. "
                "Microsoft Word yoki LibreOffice ishlayotganini tekshiring. "
                + (diagnostics[:1200] if diagnostics else "")
            )
        try:
            fitted_parts = prepare_print_question_parts(keys, pdf_map, pending)
        except QuestionsTooLong as error:
            fitted_parts = error.parts.items()
        for number, data in fitted_parts:
            part_path = part_paths[f"variant_{number}"]
            if len(PdfReader(BytesIO(data)).pages) > 2:
                long_parts[number] = data
                part_path += ".long"
            else:
                parts[number] = data
            _write_pdf_cache(part_path, data)

    if long_parts and not allow_long:
        raise QuestionsTooLong(sorted(long_parts))
    parts.update(long_parts)

    return [(variant.variant_number, parts[variant.variant_number]) for variant, _ in variant_files]


# Bitta fon ishchisi Word konvertorini bir vaqtda ko‘p ochmaslikka yordam beradi.
import itertools
from queue import PriorityQueue

_prebuild_lock = threading.Lock()
_prebuild_pending = set()
_prebuild_queue = PriorityQueue()
_prebuild_sequence = itertools.count()
_prebuild_worker_started = False


def _run_prebuild_worker():
    from django.db import close_old_connections
    from exams.models import WordNativeTest
    while True:
        _, _, test_id, kind = _prebuild_queue.get()
        close_old_connections()
        try:
            test = WordNativeTest.objects.get(pk=test_id)
            if kind == "pdf":
                build_combined_questions_pdf_from_saved_variants(test)
                build_combined_questions_pdf_from_saved_variants(test, include_title=False)
                cached_answer_sheets_pdf(test)
            else:
                prepare_cached_native_zip(test)
        except WordNativeTest.DoesNotExist:
            pass
        except Exception:
            logger.exception("Test %s uchun %s oldindan tayyorlanmadi", test_id, kind)
        finally:
            close_old_connections()
            with _prebuild_lock:
                _prebuild_pending.discard((test_id, kind))
            _prebuild_queue.task_done()


def queue_native_exports(test_ids):
    """Ko‘rinayotgan testlar uchun avval PDF, so‘ng ZIP tayyorlanadi."""
    global _prebuild_worker_started
    ids = list(dict.fromkeys(test_ids))
    if not ids:
        return
    with _prebuild_lock:
        for priority, kind in ((0, "pdf"), (1, "zip")):
            for test_id in ids:
                key = (test_id, kind)
                if key not in _prebuild_pending:
                    _prebuild_pending.add(key)
                    _prebuild_queue.put((priority, next(_prebuild_sequence), test_id, kind))
        if not _prebuild_worker_started:
            threading.Thread(target=_run_prebuild_worker, daemon=True,
                             name="native-export-preparation").start()
            _prebuild_worker_started = True


def prebuild_combined_questions_pdf(native_test):
    from django.db import transaction
    test_id = native_test.pk
    transaction.on_commit(lambda: queue_native_exports([test_id]))


@lru_cache(maxsize=512)
def _zip_export_lock(test_id):
    return threading.Lock()


def _docx_digest(data):
    """DOCX mazmunining belgisi: ichidagi fayllar bir xil bo'lsa, qayta yig'ilgan nusxada ham o'zgarmaydi."""
    try:
        with zipfile.ZipFile(BytesIO(data)) as document:
            items = sorted((item.filename, item.CRC, item.file_size) for item in document.infolist() if not item.is_dir())
    except zipfile.BadZipFile:
        return hashlib.sha256(data).digest()
    return hashlib.sha256(repr(items).encode("utf-8")).digest()


def cached_native_zip_path(native_test):
    """ZIP faqat variantlar yoki ularning ma’lumotlari o‘zgarganda qayta yaratiladi."""
    fingerprint = hashlib.sha256(b"native-zip-v2")
    fingerprint.update(repr((native_test.title, native_test.question_count)).encode("utf-8"))
    variants = list(native_test.variants.all().order_by("variant_number"))
    if not variants:
        raise ValueError("ZIP yaratish uchun variantlar topilmadi.")
    for variant in variants:
        field = variant.docx_file
        if not field:
            raise ValueError(f"{variant.variant_number}-variant Word fayli topilmadi.")
        fingerprint.update(repr((variant.pk, variant.variant_number,
            variant.student_id_number, variant.student_full_name, field.name,
            variant.answer_rows, variant.answer_key)).encode("utf-8"))
        data = _read_docx_bytes_from_field(field)
        if not data:
            raise ValueError(f"{variant.variant_number}-variant Word fayli topilmadi.")
        fingerprint.update(_docx_digest(data))
    folder = os.path.join(settings.MEDIA_ROOT, "word_native", "cache", "zip")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"test_{native_test.pk}_{fingerprint.hexdigest()[:24]}.zip")


def cached_answer_sheets_pdf(native_test):
    variants = list(native_test.variants.all().order_by("variant_number"))
    if not variants:
        raise ValueError("Titul varaqlari uchun variantlar topilmadi.")
    fingerprint = hashlib.sha256(b"answer-sheets-v1")
    fingerprint.update(repr(native_test.question_count).encode("ascii"))
    for variant in variants:
        fingerprint.update(repr((variant.variant_number, get_variant_id_number(variant),
            get_variant_student_full_name(variant))).encode("utf-8"))
    folder = os.path.join(settings.MEDIA_ROOT, "word_native", "cache", "answer_sheets")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"test_{native_test.pk}_{fingerprint.hexdigest()[:24]}.pdf")
    cached = _read_cache(path)
    if cached:
        return cached
    with _questions_pdf_lock(native_test.pk):
        cached = _read_cache(path)
        if cached:
            return cached
        data = build_combined_answer_sheets_pdf(native_test).getvalue()
        _write_pdf_cache(path, data)
        return data


def prepare_cached_native_zip(native_test):
    path = cached_native_zip_path(native_test)
    if os.path.isfile(path):
        os.utime(path)
        return path
    with _zip_export_lock(native_test.pk):
        if os.path.isfile(path):
            return path
        data = build_enhanced_zip_from_saved_variants(native_test).getvalue()
        _write_pdf_cache(path, data)
        prefix = f"test_{native_test.pk}_"
        for name in os.listdir(os.path.dirname(path)):
            if name.startswith(prefix) and name.endswith(".zip") and name != os.path.basename(path):
                try:
                    os.remove(os.path.join(os.path.dirname(path), name))
                except OSError:
                    logger.warning("Eski ZIP keshi o‘chirilmadi: %s", name)
    return path


def build_enhanced_zip_from_saved_variants(native_test):
    """
    Download saved variants and one required question-only combined PDF.
    The combined export preserves the saved question/choice ordering and OOXML.
    Combined questions are offered as DOCX and PDF, with title sheets in
    their own PDF. PDF conversion stays independent of the DOCX merge.
    """

    zip_buffer = BytesIO()
    variants = list(native_test.variants.all().order_by("variant_number"))

    with zipfile.ZipFile(zip_buffer, "w", FAST_ZIP_COMPRESSION) as zip_file:
        write_zip_folder_entry(zip_file, "01_alohida_variantlar_word")
        write_zip_folder_entry(zip_file, "02_alohida_variantlar_pdf")
        write_zip_folder_entry(zip_file, "03_umumiy_fayllar")
        write_zip_folder_entry(zip_file, "04_javob_kalitlari")

        all_answer_rows = []
        variant_files, pdf_names = [], {}
        question_documents = []
        saved_documents = {}

        for variant in variants:
            # Keep saved individual files; strip the generated answer-sheet
            # section from the in-memory copy used for the combined PDF.
            try:
                docx_bytes = _read_docx_bytes_from_field(variant.docx_file)
            except OSError as error:
                raise ValueError(f"{variant.variant_number}-variant Word faylini o‘qib bo‘lmadi. Faylni tiklab qayta urinib ko‘ring.") from error

            if docx_bytes:
                original = docx_bytes
                docx_bytes = reflow_wide_answer_tables(remove_standalone_page_breaks(docx_bytes))
                word_name = get_variant_file_name(variant, native_test)
                zip_file.writestr(
                    f"01_alohida_variantlar_word/{word_name}",
                    docx_bytes,
                )

                clean_docx = questions_only_docx(docx_bytes)
                question_documents.append(clean_docx)
                saved_documents[variant.variant_number] = docx_bytes
                pdf_names[variant.variant_number] = (get_variant_pdf_file_name(variant, native_test),
                                                     clean_docx != docx_bytes)
                variant_files.append((variant, original))

            else:
                raise ValueError(f"{variant.variant_number}-variant Word fayli topilmadi. Umumiy PDF to‘liq yaratilishi uchun faylni tiklang.")
            all_answer_rows.extend(variant.answer_rows or [])

        if not variant_files:
            raise ValueError("PDF yaratish uchun saqlangan variantlar topilmadi.")

        # Savollar PDF'i bilan bitta kesh: variantlar ikkinchi marta konvertatsiya qilinmaydi.
        with _questions_pdf_lock(native_test.pk):
            question_pdf_parts = _question_parts(native_test, variant_files)
        question_page_counts = [len(PdfReader(BytesIO(data)).pages) for _, data in question_pdf_parts]

        combined_pdf = build_combined_questions_pdf_from_saved_variants(native_test)
        zip_file.writestr("03_umumiy_fayllar/" + native_test_download_name(native_test, "barcha savollar", "pdf"), combined_pdf)
        combined_word = merge_docx_files_preserving_ooxml(
            question_documents,
            page_counts=question_page_counts,
            pages_per_variant=4,
        )
        zip_file.writestr("03_umumiy_fayllar/" + native_test_download_name(native_test, "barcha savollar", "docx"), combined_word.getvalue())
        combined_sheets = build_combined_answer_sheets_pdf(native_test, saved_documents)
        zip_file.writestr("03_umumiy_fayllar/" + native_test_download_name(native_test, "titul varaqlari", "pdf"), combined_sheets.getvalue())

        combined = PdfReader(BytesIO(combined_pdf))
        for index, (number, data) in enumerate(question_pdf_parts):
            pdf_name, has_sheet = pdf_names[number]
            if has_sheet:  # umumiy PDF'da har variant 4 bet, uchinchisi javob varaqasi
                writer = PdfWriter()
                try:
                    for page in (*PdfReader(BytesIO(data)).pages, combined.pages[index * 4 + 2]):
                        writer.add_page(page)
                    output = BytesIO()
                    writer.write(output)
                    data = output.getvalue()
                finally:
                    writer.close()
            zip_file.writestr(f"02_alohida_variantlar_pdf/{pdf_name}", data)

        answer_key_buffer = build_answer_keys_excel(
            title=native_test.title,
            all_answer_rows=all_answer_rows,
        )
        zip_file.writestr(
            "04_javob_kalitlari/" + native_test_download_name(native_test, "javob kalitlari", "xlsx"),
            answer_key_buffer.getvalue(),
        )

        answer_key_word_buffer = build_answer_keys_docx(
            title=native_test.title,
            all_answer_rows=all_answer_rows,
        )
        zip_file.writestr(
            "04_javob_kalitlari/" + native_test_download_name(native_test, "javob kalitlari", "docx"),
            answer_key_word_buffer.getvalue(),
        )

    zip_buffer.seek(0)
    return zip_buffer

