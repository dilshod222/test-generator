import random
import zipfile
import os

from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace

from django.contrib import messages
from django.core.files.base import ContentFile
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION, WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill

from .models import (
    WordNativeTest,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)
from .word_native_forms import (
    WordNativeImportForm,
    WordNativeTestEditForm,
    WordNativeScanUploadForm,
)
from .word_native_omr import process_answer_sheet_image_bytes

from .views import build_answer_sheet_image, build_answer_sheet_pdf


ANSWER_LABELS = ["A", "B", "C", "D"]

OUTPUT_FONT_NAME = "Cambria Math"
OUTPUT_FONT_SIZE_PT = 13

RED = (220, 35, 35)
DARK_BLUE = (25, 35, 120)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)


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


def normalize_paragraph_style(paragraph, left_indent_cm=0, space_after_pt=1):
    paragraph.paragraph_format.left_indent = Cm(left_indent_cm)
    paragraph.paragraph_format.first_line_indent = Cm(0)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(space_after_pt)
    paragraph.paragraph_format.line_spacing = 1.0

    for run in paragraph.runs:
        run.font.name = OUTPUT_FONT_NAME
        run.font.size = Pt(OUTPUT_FONT_SIZE_PT)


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
    source_paragraphs = list(source_cell.paragraphs)

    if not source_paragraphs:
        paragraph = document.add_paragraph()

        normalize_paragraph_style(
            paragraph=paragraph,
            left_indent_cm=left_indent_cm,
            space_after_pt=space_after_pt,
        )

        if prefix_text:
            run = paragraph.add_run(prefix_text)
            run.bold = prefix_bold
            run.font.name = OUTPUT_FONT_NAME
            run.font.size = Pt(font_size)

        return

    first_paragraph = True

    for source_paragraph in source_paragraphs:
        paragraph = document.add_paragraph()

        normalize_paragraph_style(
            paragraph=paragraph,
            left_indent_cm=left_indent_cm,
            space_after_pt=space_after_pt,
        )

        if first_paragraph and prefix_text:
            run = paragraph.add_run(prefix_text)
            run.bold = prefix_bold
            run.font.name = OUTPUT_FONT_NAME
            run.font.size = Pt(font_size)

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
        )

        first_paragraph = False


# ============================================================
# WORD TABLE PARSER
# ============================================================

def parse_native_questions_from_docx(file_path, allow_missing_answers=False):
    """
    Word jadvaldan savollarni o‘qiydi.

    6 ustunli format:
    TEST MATNI | A JAVOB | B JAVOB | C JAVOB | D JAVOB | TO‘G‘RI JAVOB

    7 ustunli format:
    T/R | TEST MATNI | A JAVOB | B JAVOB | C JAVOB | D JAVOB | TO‘G‘RI JAVOB

    Agar 1-ustun T/R bo‘lsa, tizim uni e’tiborga olmaydi.
    """

    document = Document(file_path)

    if not document.tables:
        raise ValueError("Word fayl ichida jadval topilmadi.")

    table = document.tables[0]

    if len(table.rows) < 2:
        raise ValueError("Jadvalda savollar yo‘q. Kamida header va 1 ta savol bo‘lishi kerak.")

    header_cells = table.rows[0].cells
    header_texts = [
        clean_text(cell.text).lower()
        for cell in header_cells
    ]

    has_order_column = False

    if len(header_cells) >= 7:
        first_header = header_texts[0].replace(" ", "")

        if first_header in [
            "t/r",
            "tr",
            "№",
            "no",
            "n",
            "raqam",
            "savolraqami",
            "tartibraqam",
        ]:
            has_order_column = True

    questions = []

    for row_index, row in enumerate(table.rows[1:], start=2):
        cells = row.cells

        if has_order_column:
            if len(cells) < 7:
                continue

            question_cell_index = 1
            option_a_index = 2
            option_b_index = 3
            option_c_index = 4
            option_d_index = 5
            correct_answer_index = 6

        else:
            if len(cells) < 6:
                continue

            question_cell_index = 0
            option_a_index = 1
            option_b_index = 2
            option_c_index = 3
            option_d_index = 4
            correct_answer_index = 5

        question_plain = clean_text(cells[question_cell_index].text)
        option_a_plain = clean_text(cells[option_a_index].text)
        option_b_plain = clean_text(cells[option_b_index].text)
        option_c_plain = clean_text(cells[option_c_index].text)
        option_d_plain = clean_text(cells[option_d_index].text)
        correct_answer = normalize_correct_answer(cells[correct_answer_index].text)

        is_empty_row = (
            not question_plain
            and not option_a_plain
            and not option_b_plain
            and not option_c_plain
            and not option_d_plain
            and not correct_answer
        )

        if is_empty_row:
            continue

        if not correct_answer and not allow_missing_answers:
            raise ValueError(
                f"{row_index}-qatorda to‘g‘ri javob noto‘g‘ri. Faqat A, B, C yoki D bo‘lishi kerak."
            )

        questions.append({
            "source_row": row_index,
            "question_cell": cells[question_cell_index],
            "options": [
                {"original_label": "A", "cell": cells[option_a_index]},
                {"original_label": "B", "cell": cells[option_b_index]},
                {"original_label": "C", "cell": cells[option_c_index]},
                {"original_label": "D", "cell": cells[option_d_index]},
            ],
            "correct_original_label": correct_answer,
        })

    if not questions:
        raise ValueError("Word fayldan savollar o‘qilmadi.")

    return questions


# ============================================================
# DOCX GENERATOR
# ============================================================

def configure_document(document):
    section = document.sections[0]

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


def add_title(document, title, variant_number):
    title_paragraph = document.add_paragraph()
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_paragraph.paragraph_format.space_after = Pt(4)

    title_run = title_paragraph.add_run(title)
    title_run.bold = True
    title_run.font.name = OUTPUT_FONT_NAME
    title_run.font.size = Pt(16)

    variant_paragraph = document.add_paragraph()
    variant_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    variant_paragraph.paragraph_format.space_after = Pt(10)

    variant_run = variant_paragraph.add_run(f"Variant {variant_number}")
    variant_run.bold = True
    variant_run.font.name = OUTPUT_FONT_NAME
    variant_run.font.size = Pt(15)


def start_two_column_questions_section(document):
    section = document.add_section(WD_SECTION.CONTINUOUS)

    section.top_margin = Cm(1.2)
    section.bottom_margin = Cm(1.2)
    section.left_margin = Cm(1.4)
    section.right_margin = Cm(1.4)

    set_section_columns(section, 2, space_twips="720")


def add_native_question(document, question_number, question_cell, option_items):
    copy_cell_content_as_paragraphs(
        document=document,
        source_cell=question_cell,
        prefix_text=f"{question_number}. ",
        prefix_bold=True,
        left_indent_cm=0,
        font_size=OUTPUT_FONT_SIZE_PT,
        space_after_pt=2,
    )

    for item in option_items:
        label = item["new_label"]
        source_cell = item["cell"]

        copy_cell_content_as_paragraphs(
            document=document,
            source_cell=source_cell,
            prefix_text=f"{label}) ",
            prefix_bold=False,
            left_indent_cm=0,
            font_size=OUTPUT_FONT_SIZE_PT,
            space_after_pt=1,
        )

    spacer = document.add_paragraph()

    normalize_paragraph_style(
        paragraph=spacer,
        left_indent_cm=0,
        space_after_pt=4,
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


def add_answer_sheet_image_to_docx(document, variant_number, question_count):
    """
    Javoblar varaqasini Word fayl oxiriga rasm ko‘rinishida qo‘shadi.
    Variant raqami build_answer_sheet_pdf ichida avtomatik bo‘yalgan bo‘ladi.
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
):
    document = Document()

    configure_document(document)

    add_title(document, title, variant_number)
    start_two_column_questions_section(document)

    variant_questions = list(questions)

    if shuffle_questions:
        random.shuffle(variant_questions)

    answer_key_rows = []

    for output_question_number, question in enumerate(variant_questions, start=1):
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

        answer_key_rows.append({
            "variant": variant_number,
            "question_number": output_question_number,
            "correct_answer": correct_new_label,
            "source_row": question["source_row"],
            "source_number": question.get("source_number", question["source_row"] - 1),
            "options": [{"original_label": o["original_label"], "label": o["new_label"]} for o in options],
        })

    if include_answer_sheet:
        add_answer_sheet_image_to_docx(
            document=document,
            variant_number=variant_number,
            question_count=len(variant_questions),
        )

    output = BytesIO()
    document.save(output)
    output.seek(0)

    return output, answer_key_rows


# ============================================================
# SAVED VARIANTS / ZIP / EXCEL
# ============================================================

def build_answer_keys_excel(title, all_answer_rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Answer keys"

    sheet.append(["Test", title])
    sheet.append([])

    headers = [
        "Variant",
        "Savol raqami",
        "To‘g‘ri javob",
        "Worddagi asl qator",
    ]

    sheet.append(headers)

    header_row = 3
    header_fill = PatternFill("solid", fgColor="D9EAF7")

    for cell in sheet[header_row]:
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    for row in all_answer_rows:
        sheet.append([
            row["variant"],
            row["question_number"],
            row["correct_answer"],
            row["source_row"],
        ])

    for column_cells in sheet.columns:
        max_length = 0
        column_letter = column_cells[0].column_letter

        for cell in column_cells:
            value = str(cell.value) if cell.value is not None else ""
            max_length = max(max_length, len(value))

        sheet.column_dimensions[column_letter].width = max_length + 3

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    return output


def save_variants_for_native_test(native_test, questions):
    native_test.variants.all().delete()

    for variant_number in range(1, native_test.variant_count + 1):
        docx_buffer, answer_rows = build_variant_docx(
            title=native_test.title,
            variant_number=variant_number,
            questions=questions,
            shuffle_questions=native_test.shuffle_questions,
            shuffle_options=native_test.shuffle_options,
            include_answer_sheet=native_test.include_answer_sheet,
        )

        answer_key = {
            str(row["question_number"]): row["correct_answer"]
            for row in answer_rows
        }

        variant = WordNativeVariant.objects.create(
            native_test=native_test,
            variant_number=variant_number,
            answer_key=answer_key,
            answer_rows=answer_rows,
        )

        filename = f"native_test_{native_test.id}_variant_{variant_number}.docx"

        variant.docx_file.save(
            filename,
            ContentFile(docx_buffer.getvalue()),
            save=True,
        )

    native_test.question_count = len(questions)
    native_test.save(update_fields=["question_count", "updated_at"])


def build_zip_from_saved_variants(native_test):
    zip_buffer = BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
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

            all_answer_rows.extend(variant.answer_rows)

        answer_key_buffer = build_answer_keys_excel(
            title=native_test.title,
            all_answer_rows=all_answer_rows,
        )

        zip_file.writestr(
            "answer_keys.xlsx",
            answer_key_buffer.getvalue(),
        )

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

            if not uploaded_file.name.lower().endswith(".docx"):
                messages.error(request, "Faqat .docx formatdagi Word fayl yuklang.")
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

    response = HttpResponse(
        file_content,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="variant_{variant.variant_number}.docx"'
    )

    return response


def word_native_zip_download_view(request, native_test_id):
    native_test = get_object_or_404(WordNativeTest, id=native_test_id)

    zip_buffer = build_zip_from_saved_variants(native_test)
    safe_title = make_safe_filename(native_test.title)

    response = HttpResponse(
        zip_buffer.getvalue(),
        content_type="application/zip",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="{safe_title}_variants.zip"'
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

    raise ValueError("Faqat .jpg, .jpeg, .png, .webp yoki .zip yuklang.")


def compare_detected_answers_with_key(detected_answers, answer_key):
    correct_count = 0
    wrong_questions = []
    blank_questions = []
    multiple_questions = []

    total_questions = len(answer_key)

    for question_number_text, correct_answer in answer_key.items():
        detected_answer = detected_answers.get(str(question_number_text), "BLANK")

        if detected_answer == correct_answer:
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

    if request.method == "POST":
        form = WordNativeScanUploadForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["scan_file"]
            fill_threshold = form.cleaned_data["fill_threshold"]

            try:
                scan_files = extract_scan_files(uploaded_file)

                try:
                    uploaded_file.seek(0)
                except Exception:
                    pass

                session = WordNativeScanSession.objects.create(
                    native_test=native_test,
                    upload_file=uploaded_file,
                )

                for file_name, image_bytes in scan_files:
                    try:
                        omr_result = process_answer_sheet_image_bytes(
                            image_bytes=image_bytes,
                            question_count=native_test.question_count,
                            fill_threshold=fill_threshold,
                        )

                        detected_variant_number = omr_result["variant_number"]
                        detected_answers = omr_result["detected_answers"]

                        if detected_variant_number is None:
                            WordNativeScanResult.objects.create(
                                session=session,
                                file_name=file_name,
                                detected_answers=detected_answers,
                                total_questions=native_test.question_count,
                                status="error",
                                error_message="Variant raqami aniqlanmadi.",
                            )
                            continue

                        variant = native_test.variants.filter(
                            variant_number=detected_variant_number,
                        ).first()

                        if not variant:
                            WordNativeScanResult.objects.create(
                                session=session,
                                file_name=file_name,
                                detected_variant_number=detected_variant_number,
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
                            file_name=file_name,
                            detected_variant_number=detected_variant_number,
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

def build_result_payload(result):
    detected_summary = []
    answer_key_summary = []
    correct_questions = []
    wrong_questions_all = []

    total_questions = result.total_questions or 0

    for question_number in range(1, total_questions + 1):
        question_key = str(question_number)

        detected_answer = result.detected_answers.get(question_key, "-")

        if result.variant and result.variant.answer_key:
            correct_answer = result.variant.answer_key.get(question_key, "-")
        else:
            correct_answer = "-"

        is_correct = detected_answer == correct_answer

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
            "answer": correct_answer,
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
    results = session.results.all().order_by("id")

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

            detected = result.detected_answers.get(q, "BLANK")
            correct = result.variant.answer_key.get(q) if result.variant else None

            if detected == correct:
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


def set_docx_cell_text(cell, text, bold=False, size=9):
    cell.text = ""

    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = paragraph.add_run(str(text))
    run.bold = bold
    run.font.name = OUTPUT_FONT_NAME
    run.font.size = Pt(size)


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
    title_run.font.size = Pt(16)

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle_run = subtitle.add_run(
        f"{session.native_test.title} · Session #{session.id}"
    )
    subtitle_run.font.name = OUTPUT_FONT_NAME
    subtitle_run.font.size = Pt(11)

    document.add_paragraph("")

    results = session.results.all().order_by("id")

    prepared_results = [
        build_result_payload(result)
        for result in results
    ]

    table = document.add_table(rows=1, cols=11)
    table.style = "Table Grid"
    table.autofit = True

    headers = [
        "Fayl",
        "Variant",
        "Natija",
        "Foiz",
        "To‘g‘ri savollar",
        "Xato savollar",
        "Bo‘sh",
        "2 ta javob",
        "O‘quvchi belgilagan javoblar",
        "To‘g‘ri javoblar",
        "Status",
    ]

    header_cells = table.rows[0].cells

    for index, header in enumerate(headers):
        set_docx_cell_text(
            header_cells[index],
            header,
            bold=True,
            size=8,
        )

    for item in prepared_results:
        result = item["result"]
        row_cells = table.add_row().cells

        if result.status == "ok":
            variant_text = f"Variant {result.detected_variant_number}"
            result_text = f"{result.correct_count}/{result.total_questions}"
            percent_text = f"{result.score_percent}%"
            status_text = "OK"
        else:
            variant_text = "-"
            result_text = "-"
            percent_text = "-"
            status_text = f"ERROR: {result.error_message}"

        all_wrong_questions = sorted(
            set(
                list(result.wrong_questions)
                + list(result.blank_questions)
                + list(result.multiple_questions)
            )
        )

        row_values = [
            result.file_name,
            variant_text,
            result_text,
            percent_text,
            join_numbers(item["correct_questions"]),
            join_numbers(all_wrong_questions),
            join_numbers(result.blank_questions),
            join_numbers(result.multiple_questions),
            join_answer_pairs(item["detected_summary"]),
            join_answer_pairs(item["answer_key_summary"]),
            status_text,
        ]

        for index, value in enumerate(row_values):
            set_docx_cell_text(
                row_cells[index],
                value,
                bold=False,
                size=7,
            )

    document.add_page_break()

    stats_title = document.add_paragraph()
    stats_title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    stats_run = stats_title.add_run("SAVOLLAR STATISTIKASI")
    stats_run.bold = True
    stats_run.font.name = OUTPUT_FONT_NAME
    stats_run.font.size = Pt(14)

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

            detected = result.detected_answers.get(q, "BLANK")
            correct = result.variant.answer_key.get(q) if result.variant else None

            if detected == correct:
                question_stats[q]["correct"] += 1
            elif detected == "BLANK":
                question_stats[q]["blank"] += 1
                question_stats[q]["wrong"] += 1
            elif detected == "MULTIPLE":
                question_stats[q]["multiple"] += 1
                question_stats[q]["wrong"] += 1
            else:
                question_stats[q]["wrong"] += 1

    stats_table = document.add_table(rows=1, cols=6)
    stats_table.style = "Table Grid"

    stats_headers = [
        "Savol",
        "Jami",
        "To‘g‘ri",
        "Xato",
        "Bo‘sh",
        "2 ta javob",
    ]

    for index, header in enumerate(stats_headers):
        set_docx_cell_text(
            stats_table.rows[0].cells[index],
            header,
            bold=True,
            size=9,
        )

    question_stats_list = list(question_stats.values())
    question_stats_list.sort(key=lambda item: item["question_number"])

    for item in question_stats_list:
        row_cells = stats_table.add_row().cells

        row_values = [
            item["question_number"],
            item["total"],
            item["correct"],
            item["wrong"],
            item["blank"],
            item["multiple"],
        ]

        for index, value in enumerate(row_values):
            set_docx_cell_text(
                row_cells[index],
                value,
                bold=False,
                size=9,
            )

    output = BytesIO()
    document.save(output)
    output.seek(0)

    return output


def word_native_scan_docx_download_view(request, session_id):
    session = get_object_or_404(WordNativeScanSession, id=session_id)

    docx_buffer = build_scan_results_docx(session)

    response = HttpResponse(
        docx_buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="scan_results_{session.id}.docx"'
    )

    return response


def word_native_scan_excel_download_view(request, session_id):
    session = get_object_or_404(WordNativeScanSession, id=session_id)
    results = session.results.all().order_by("id")

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = "Individual results"

    headers = [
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

    for result in results:
        sheet.append([
            result.file_name,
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
            detected = result.detected_answers.get(q_text, "BLANK")
            correct = result.variant.answer_key.get(q_text, "")

            raw_sheet.append([
                result.file_name,
                result.detected_variant_number,
                q,
                detected,
                correct,
                "YES" if detected == correct else "NO",
            ])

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