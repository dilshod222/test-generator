import base64
import os
import re
import tempfile
from io import BytesIO
from types import SimpleNamespace
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

from pypdf import PdfReader, PdfWriter
import fitz

from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .forms import (
    QuestionSetForm,
    QuestionForm,
    GenerateFromQuestionSetForm,
    GeneratedTestEditForm,
    WordImportForm,
AnswerSheetGeneratorForm
)
from exams.models import QuestionSet, Question, GeneratedTest, TestVariant
from exams.services.question_sets import (
    create_generated_test_from_question_set,
    populate_generated_test,
)


def home(request):
    question_sets = QuestionSet.objects.all().order_by('-created_at')
    generated_tests = GeneratedTest.objects.all().order_by('-created_at')[:10]

    return render(
        request,
        'exams/home.html',
        {
            'question_sets': question_sets,
            'generated_tests': generated_tests,
        }
    )


def question_set_list(request):
    question_sets = QuestionSet.objects.all().order_by('-created_at')
    return render(request, 'exams/question_set_list.html', {'question_sets': question_sets})


def question_set_create(request):
    if request.method == 'POST':
        form = QuestionSetForm(request.POST)

        if form.is_valid():
            question_set = form.save(commit=False)
            question_set.grade = 4
            question_set.save()

            messages.success(request, "Test bank yaratildi.")
            return redirect('question_set_detail', question_set_id=question_set.id)

    else:
        form = QuestionSetForm()

    return render(request, 'exams/question_set_form.html', {'form': form})


def question_set_detail(request, question_set_id):
    question_set = get_object_or_404(QuestionSet, id=question_set_id)
    questions = question_set.questions.all().order_by('id')
    generated_tests = question_set.generated_tests.all().order_by('-created_at')

    return render(
        request,
        'exams/question_set_detail.html',
        {
            'question_set': question_set,
            'questions': questions,
            'generated_tests': generated_tests,
        }
    )


def question_set_edit(request, question_set_id):
    question_set = get_object_or_404(QuestionSet, id=question_set_id)

    if request.method == 'POST':
        form = QuestionSetForm(request.POST, instance=question_set)

        if form.is_valid():
            question_set = form.save(commit=False)
            question_set.grade = 4
            question_set.save()

            messages.success(request, "Test bank yangilandi.")
            return redirect('question_set_detail', question_set_id=question_set.id)

    else:
        form = QuestionSetForm(instance=question_set)

    return render(request, 'exams/question_set_form.html', {'form': form})


def question_set_delete(request, question_set_id):
    question_set = get_object_or_404(QuestionSet, id=question_set_id)

    if request.method == 'POST':
        question_set.delete()
        messages.success(request, "Test bank o‘chirildi.")
        return redirect('question_set_list')

    return render(
        request,
        'exams/question_set_confirm_delete.html',
        {'question_set': question_set}
    )


def question_create(request, question_set_id):
    question_set = get_object_or_404(QuestionSet, id=question_set_id)

    if request.method == 'POST':
        form = QuestionForm(request.POST, request.FILES)

        if form.is_valid():
            question = form.save(commit=False)
            question.question_set = question_set
            question.subject = question_set.subject
            question.grade = question_set.grade
            question.save()

            messages.success(request, "Savol qo‘shildi.")
            return redirect('question_set_detail', question_set_id=question_set.id)

    else:
        form = QuestionForm()

    return render(
        request,
        'exams/question_form.html',
        {
            'form': form,
            'question_set': question_set,
        }
    )


def question_edit(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    question_set = question.question_set

    if request.method == 'POST':
        form = QuestionForm(request.POST, request.FILES, instance=question)

        if form.is_valid():
            edited_question = form.save(commit=False)

            if question_set:
                edited_question.question_set = question_set
                edited_question.subject = question_set.subject
                edited_question.grade = question_set.grade

            edited_question.save()

            messages.success(request, "Savol yangilandi.")

            if question_set:
                return redirect('question_set_detail', question_set_id=question_set.id)

            return redirect('question_set_list')

    else:
        form = QuestionForm(instance=question)

    return render(
        request,
        'exams/question_form.html',
        {
            'form': form,
            'question_set': question_set,
        }
    )


def question_delete(request, question_id):
    question = get_object_or_404(Question, id=question_id)
    question_set = question.question_set

    if request.method == 'POST':
        question.delete()
        messages.success(request, "Savol o‘chirildi.")

        if question_set:
            return redirect('question_set_detail', question_set_id=question_set.id)

        return redirect('question_set_list')

    return render(
        request,
        'exams/question_confirm_delete.html',
        {
            'question': question,
            'question_set': question_set,
        }
    )


def generate_from_question_set(request, question_set_id):
    question_set = get_object_or_404(QuestionSet, id=question_set_id)

    if request.method == 'POST':
        form = GenerateFromQuestionSetForm(request.POST)

        if form.is_valid():
            try:
                generated_test = create_generated_test_from_question_set(
                    question_set=question_set,
                    variant_count=form.cleaned_data['variant_count'],
                    shuffle_options=form.cleaned_data['shuffle_options'],
                )

                messages.success(request, "Random variantlar yaratildi.")
                return redirect('generated_test_detail', generated_test_id=generated_test.id)

            except ValueError as error:
                messages.error(request, str(error))

    else:
        form = GenerateFromQuestionSetForm()

    return render(
        request,
        'exams/generate_from_question_set.html',
        {
            'form': form,
            'question_set': question_set,
        }
    )


def generated_test_list(request):
    generated_tests = GeneratedTest.objects.all().order_by('-created_at')
    return render(request, 'exams/generated_test_list.html', {'generated_tests': generated_tests})


def generated_test_detail(request, generated_test_id):
    generated_test = get_object_or_404(GeneratedTest, id=generated_test_id)
    variants = generated_test.variants.all().order_by('variant_number')

    return render(
        request,
        'exams/generated_test_detail.html',
        {
            'generated_test': generated_test,
            'variants': variants,
        }
    )


def generated_test_edit(request, generated_test_id):
    generated_test = get_object_or_404(GeneratedTest, id=generated_test_id)

    if not generated_test.question_set:
        messages.error(request, "Bu test eski formatda yaratilgan. Uni qayta generatsiya qilib bo‘lmaydi.")
        return redirect('generated_test_detail', generated_test_id=generated_test.id)

    if request.method == 'POST':
        form = GeneratedTestEditForm(request.POST, instance=generated_test)

        if form.is_valid():
            try:
                populate_generated_test(
                    generated_test=generated_test,
                    question_set=generated_test.question_set,
                    variant_count=form.cleaned_data['variant_count'],
                    shuffle_options=form.cleaned_data['shuffle_options'],
                )

                messages.success(request, "Variantlar qayta generatsiya qilindi.")
                return redirect('generated_test_detail', generated_test_id=generated_test.id)

            except ValueError as error:
                messages.error(request, str(error))

    else:
        form = GeneratedTestEditForm(instance=generated_test)

    return render(
        request,
        'exams/generated_test_edit.html',
        {
            'form': form,
            'generated_test': generated_test,
        }
    )


def generated_test_delete(request, generated_test_id):
    generated_test = get_object_or_404(GeneratedTest, id=generated_test_id)

    if request.method == 'POST':
        question_set_id = generated_test.question_set.id if generated_test.question_set else None
        generated_test.delete()

        messages.success(request, "Yaratilgan random variantlar o‘chirildi.")

        if question_set_id:
            return redirect('question_set_detail', question_set_id=question_set_id)

        return redirect('generated_test_list')

    return render(
        request,
        'exams/generated_test_confirm_delete.html',
        {'generated_test': generated_test}
    )


# =========================
# PDF ANSWER SHEET FUNCTIONS
# =========================

ANSWER_SHEET_LEFT_RATIO = 0.50
ANSWER_SHEET_RIGHT_RATIO = 0.50
ANSWER_SHEET_MAX_COLUMNS = 3
ANSWER_SHEET_COLUMN_SIZE = 30


def make_answer_sheet_columns(question_count, column_size=ANSWER_SHEET_COLUMN_SIZE, max_columns=ANSWER_SHEET_MAX_COLUMNS):
    """
    A5-compatible layout uchun savollarni 30 talik bloklarga ajratadi.

    Muhim: blok kengligi har doim 3 ustunli layout bo‘yicha hisoblanadi.
    Ya'ni 20 ta savol berilsa ham birinchi blok butun sahifaga cho‘zilmaydi,
    faqat 1–30 blokining yuqori qismida 1–20 savollar chiqadi.
    Bu skaner koordinatalarini barqaror ushlab turadi.
    """

    safe_count = max(0, min(int(question_count or 0), column_size * max_columns))
    numbers = list(range(1, safe_count + 1))
    columns = []

    for start in range(0, len(numbers), column_size):
        columns.append(numbers[start:start + column_size])

    return columns


def get_variant_digits(variant_number):
    """
    1   -> [0, 0, 1]
    4   -> [0, 0, 4]
    12  -> [0, 1, 2]
    125 -> [1, 2, 5]
    """
    try:
        variant_number = int(variant_number)
    except Exception:
        variant_number = 0

    variant_number = max(0, variant_number) % 1000

    return [
        variant_number // 100,
        (variant_number // 10) % 10,
        variant_number % 10,
    ]


def draw_bubble(
    c,
    x,
    y,
    label,
    radius=6,
    stroke_color=colors.red,
    fill_inner=False,
    inner_fill_color=None,
    text_color=None,
    line_width=1.0,
    font_name="Helvetica-Bold",
    font_size=7,
):
    """
    OMR bubble chizadi. Variant raqami uchun fill_inner=True bo'lsa,
    marker aynan bubble markaziga chiziladi.
    """
    if inner_fill_color is None:
        inner_fill_color = colors.Color(0.10, 0.16, 0.52)

    if text_color is None:
        text_color = stroke_color

    c.setStrokeColor(stroke_color)
    c.setLineWidth(line_width)
    c.circle(x, y, radius, stroke=1, fill=0)

    if fill_inner:
        c.setFillColor(inner_fill_color)
        c.circle(x, y, radius * 0.72, stroke=0, fill=1)

    c.setFillColor(text_color)
    c.setFont(font_name, font_size)
    c.drawCentredString(x, y - 2.4, str(label))


def draw_fitted_center_text(c, text, x_center, y, max_width, font_name="Helvetica-Bold", max_font_size=10, min_font_size=6):
    text = str(text or "").strip()

    if not text:
        return

    font_size = max_font_size

    while font_size > min_font_size and c.stringWidth(text, font_name, font_size) > max_width:
        font_size -= 0.5

    if c.stringWidth(text, font_name, font_size) > max_width:
        while text and c.stringWidth(text + "...", font_name, font_size) > max_width:
            text = text[:-1]
        text = text + "..." if text else ""

    if not text:
        return

    c.setFillColor(colors.black)
    c.setFont(font_name, font_size)
    c.drawCentredString(x_center, y, text)


def draw_student_box(c, x, y_top, width, height, label, red, value=None):
    y_bottom = y_top - height

    c.setStrokeColor(red)
    c.setLineWidth(1.2)
    c.line(x, y_bottom, x + width, y_bottom)

    c.setFillColor(red)
    c.setFont("Helvetica", 8)
    c.drawCentredString(x + width / 2, y_top - 12, label)

    if value:
        draw_fitted_center_text(
            c=c,
            text=value,
            x_center=x + width / 2,
            y=y_top - height + 13,
            max_width=width - 16,
            font_name="Helvetica-Bold",
            max_font_size=9.5,
            min_font_size=6.0,
        )

    return y_bottom


def get_fixed_digit_string(value, digit_count):
    """
    OMR uchun raqamni qat'iy xonali stringga keltiradi.

    Misollar:
    - digit_count=3: 1 -> 001
    - digit_count=4: 1 -> 0001, 1582 -> 1582
    """

    if value in [None, ""]:
        return None

    try:
        number = int(value)
    except Exception:
        return None

    if number < 0:
        return None

    number = number % (10 ** digit_count)

    return f"{number:0{digit_count}d}"


def draw_numeric_omr_grid(
    c,
    x,
    top_y,
    width,
    title,
    headers,
    selected_digits,
    red,
    blue_fill,
    section_height,
    note,
):
    """
    Variant/ID kabi raqamli OMR blokini chizadi.
    Variant bloki 3 xonali, ID bloki 4 xonali bo'lishi mumkin.
    """

    digit_count = len(headers)
    bottom_y = top_y - section_height

    c.setStrokeColor(red)
    c.setLineWidth(1.4)
    c.line(x, bottom_y, x + width, bottom_y)

    c.setFillColor(red)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(x + width / 2, top_y - 16, title)

    grid_left = x + 10
    grid_right = x + width - 10
    grid_width = grid_right - grid_left
    digit_col_width = grid_width / digit_count

    grid_top = top_y - 36
    grid_bottom = bottom_y + 34

    c.setLineWidth(0.9)
    c.rect(
        grid_left,
        grid_bottom,
        grid_width,
        grid_top - grid_bottom,
        stroke=1,
        fill=0,
    )

    header_y = grid_top - 14
    c.line(grid_left, header_y, grid_right, header_y)

    for i in range(1, digit_count):
        line_x = grid_left + digit_col_width * i
        c.line(line_x, grid_bottom, line_x, grid_top)

    c.setFont("Helvetica-Bold", 6.2)
    c.setFillColor(red)

    for index, header in enumerate(headers):
        c.drawCentredString(
            grid_left + digit_col_width * (index + 0.5),
            grid_top - 10,
            header,
        )

    row_start_y = header_y - 12
    row_gap = min(15.0, (row_start_y - grid_bottom - 8) / 9)

    for digit in range(10):
        y = row_start_y - digit * row_gap

        for col_index in range(digit_count):
            selected_digit = None

            if selected_digits and col_index < len(selected_digits):
                try:
                    selected_digit = int(selected_digits[col_index])
                except Exception:
                    selected_digit = None

            draw_bubble(
                c,
                grid_left + digit_col_width * (col_index + 0.5),
                y,
                digit,
                radius=5.7,
                stroke_color=red,
                fill_inner=(digit == selected_digit),
                inner_fill_color=blue_fill,
                line_width=1.0,
                font_size=6.4,
            )

    c.setFont("Helvetica", 6.3)
    c.setFillColor(red)
    c.drawCentredString(x + width / 2, bottom_y + 13, note)

    return bottom_y

def split_student_full_name(student_full_name):
    student_full_name = " ".join(str(student_full_name or "").split())

    if not student_full_name:
        return "", ""

    parts = student_full_name.split(" ", 1)
    family_name = parts[0].strip()
    first_name = parts[1].strip() if len(parts) > 1 else ""

    return family_name, first_name


def build_answer_sheet_pdf(variant, question_count, id_number=None, student_full_name=None):
    """
    A5/A4 OMR javoblar varaqasi — answer-sheet download uchun yangi layout.

    Muhim:
    - Katta "JAVOBLAR VARAQASI" title olib tashlandi.
    - O'quvchi ma'lumotlari, ID raqami va Variant raqami yuqoriga ko'chirildi.
    - O'quvchi qo'lda yozishi uchun ma'lumotlar bloki balandroq qilindi.
    - Pastdagi instruction/registration belgilar olib tashlandi.
    - A/B/C/D bubble o'lchamlari oldingi yoqqan o'lchamda qoldirildi.
    """

    buffer = BytesIO()

    page_width, page_height = A4
    c = canvas.Canvas(buffer, pagesize=A4)

    red = colors.Color(0.86, 0.05, 0.05)
    blue_fill = colors.Color(0.10, 0.16, 0.52)

    variant_number_raw = getattr(variant, "variant_number", None)
    variant_digits = get_fixed_digit_string(variant_number_raw, 3)

    # Default holat:
    # - o'quvchi ro'yxati / alohida ID berilmasa, ID = Variant bo'ladi;
    # - masalan Variant 7 -> Variant 007, ID 0007 avtomatik bo'yaladi.
    #
    # Maxsus holat:
    # - o'quvchi ro'yxati bilan id_number berilsa, ID alohida olinadi;
    # - variant_number va id_number har xil bo'lishi mumkin.
    effective_id_number = id_number
    if effective_id_number in [None, ""]:
        effective_id_number = variant_number_raw

    id_digits = get_fixed_digit_string(effective_id_number, 4)
    family_name, first_name = split_student_full_name(student_full_name)

    try:
        question_count = int(question_count or 90)
    except Exception:
        question_count = 90

    question_count = max(1, min(question_count, 90))

    # Virtual reference canvas. Bu sxema faqat varaqani yuklash/generation uchun.
    V_W = 1053.0
    V_H = 1494.0
    sx = page_width / V_W
    sy = page_height / V_H

    def px(x):
        return x * sx

    def py(y):
        return page_height - y * sy

    def fs(size_px):
        return size_px * sy

    def line(x1, y1, x2, y2, width_px=1.4):
        c.setStrokeColor(red)
        c.setLineWidth(width_px * sy)
        c.line(px(x1), py(y1), px(x2), py(y2))

    def rounded_rect(x1, y1, x2, y2, width_px=1.35, radius_px=7):
        c.setStrokeColor(red)
        c.setLineWidth(width_px * sy)
        c.roundRect(
            px(x1),
            py(y2),
            (x2 - x1) * sx,
            (y2 - y1) * sy,
            radius_px * sy,
            stroke=1,
            fill=0,
        )

    def text_center(x, y, text, font_name="Helvetica-Bold", size_px=20, color=None):
        if color is None:
            color = red
        c.setFillColor(color)
        c.setFont(font_name, fs(size_px))
        c.drawCentredString(px(x), py(y) - fs(size_px) * 0.36, str(text))

    def text_left(x, y, text, font_name="Helvetica-Bold", size_px=14, color=None):
        if color is None:
            color = red
        c.setFillColor(color)
        c.setFont(font_name, fs(size_px))
        c.drawString(px(x), py(y) - fs(size_px) * 0.35, str(text))

    def text_right(x, y, text, font_name="Helvetica-Bold", size_px=14, color=None):
        if color is None:
            color = red
        c.setFillColor(color)
        c.setFont(font_name, fs(size_px))
        c.drawRightString(px(x), py(y) - fs(size_px) * 0.35, str(text))

    def bubble(x, y, label, radius_px=14.6, font_px=17.5, selected=False):
        draw_bubble(
            c,
            px(x),
            py(y),
            label,
            radius=radius_px * sy,
            stroke_color=red,
            fill_inner=selected,
            inner_fill_color=blue_fill,
            line_width=1.45 * sy,
            font_size=fs(font_px),
        )

    # ========================================================
    # TOP AREA: STUDENT INFO + ID/VARIANT
    # ========================================================
    top_y1 = 18
    top_y2 = 326

    info_x1 = 22
    info_x2 = 452
    num_x1 = 470
    num_x2 = 1031

    rounded_rect(info_x1, top_y1, info_x2, top_y2, width_px=1.45, radius_px=7)
    rounded_rect(num_x1, top_y1, num_x2, top_y2, width_px=1.45, radius_px=7)

    # Student info: balandroq, oddiy odam A5 da ham yozishi uchun.
    text_center((info_x1 + info_x2) / 2, 45, "O'quvchi ma'lumotlari", "Helvetica-Bold", 17)

    def student_line(label, y, value=""):
        label_x = info_x1 + 28
        line_start = info_x1 + 128
        line_end = info_x2 - 28

        text_left(label_x, y - 5, label, "Helvetica-Bold", 16)
        line(line_start, y, line_end, y, width_px=1.1)

        if value:
            c.setFillColor(colors.black)
            c.setFont("Helvetica-Bold", fs(24))
            c.drawCentredString(
                px((line_start + line_end) / 2),
                py(y) + fs(24) * 0.13,
                str(value)[:24],
            )

    student_line("Familya", 95, family_name)
    student_line("Ism", 155, first_name)
    student_line("Sinfi", 215)
    student_line("Guruh", 275)

    # ID/Variant: tepada, bubble'lar oldingi katta o'lchamda.
    digit_radius = 12.8

    def draw_horizontal_omr_rows(title, title_y, labels, row_ys, selected_text=None):
        text_center((num_x1 + num_x2) / 2, title_y, title, "Helvetica-Bold", 16)

        selected_digits = None
        if selected_text:
            selected_digits = [int(ch) for ch in selected_text]

        label_x = num_x1 + 70
        digits_left = num_x1 + 125
        digits_right = num_x2 - 28
        digit_xs = [
            digits_left + i * ((digits_right - digits_left) / 9.0)
            for i in range(10)
        ]

        for place_index, (place_label, y) in enumerate(zip(labels, row_ys)):
            text_right(label_x, y, place_label, "Helvetica-Bold", 13)

            for digit, x in enumerate(digit_xs):
                selected = bool(
                    selected_digits
                    and place_index < len(selected_digits)
                    and selected_digits[place_index] == digit
                )

                bubble(
                    x,
                    y,
                    digit,
                    radius_px=digit_radius,
                    font_px=13.3,
                    selected=selected,
                )

    draw_horizontal_omr_rows(
        title="ID raqami",
        title_y=42,
        labels=["Ming", "Yuz", "O'n", "Bir"],
        row_ys=[75, 107, 139, 171],
        selected_text=id_digits,
    )

    line(num_x1 + 18, 191, num_x2 - 18, 191, width_px=1.0)

    draw_horizontal_omr_rows(
        title="Variant raqami",
        title_y=214,
        labels=["Yuz", "O'n", "Bir"],
        row_ys=[245, 276, 307],
        selected_text=variant_digits,
    )

    # ========================================================
    # ANSWER PANELS: 1-30, 31-60, 61-90
    # ========================================================
    panel_top = 348
    panel_bottom = 1478
    panel_left = 22
    panel_gap = 15
    panel_w = (1053 - panel_left * 2 - panel_gap * 2) / 3
    header_h = 50

    marker_size = 13
    number_rel_x = 48
    bubble_rel_xs = [112, 172, 232, 292]

    row_start_y = panel_top + header_h + 21
    row_gap = (panel_bottom - 25 - row_start_y) / 29.0

    for col_index in range(3):
        x1 = panel_left + col_index * (panel_w + panel_gap)
        x2 = x1 + panel_w

        rounded_rect(x1, panel_top, x2, panel_bottom, width_px=1.45, radius_px=7)
        line(x1, panel_top + header_h, x2, panel_top + header_h, width_px=1.35)

        c.setFillColor(red)
        c.rect(
            px(x1 + 38),
            py(panel_top + 26) - marker_size * sy / 2,
            marker_size * sx,
            marker_size * sy,
            stroke=0,
            fill=1,
        )

        for label, rel_x in zip(["A", "B", "C", "D"], bubble_rel_xs):
            text_center(x1 + rel_x, panel_top + 29, label, "Helvetica-Bold", 24)

        start_question = col_index * 30 + 1

        for row_index in range(30):
            question_number = start_question + row_index

            if question_number > question_count:
                continue

            y = row_start_y + row_index * row_gap

            text_right(x1 + number_rel_x + 7, y, question_number, "Helvetica", 18)

            for label, rel_x in zip(["A", "B", "C", "D"], bubble_rel_xs):
                bubble(
                    x1 + rel_x,
                    y,
                    label,
                    radius_px=14.6,
                    font_px=17.5,
                    selected=False,
                )

    c.showPage()
    c.save()

    buffer.seek(0)
    return buffer


def build_answer_sheet_image(variant, question_count, id_number=None, student_full_name=None):
    """
    PDF answer sheet'ni PNG rasmga aylantiradi.
    Variant raqami PDF chizilayotgan paytda avtomatik bo'yaladi.
    """
    pdf_buffer = build_answer_sheet_pdf(
        variant=variant,
        question_count=question_count,
        id_number=id_number,
        student_full_name=student_full_name,
    )

    pdf_bytes = pdf_buffer.getvalue()
    pdf_document = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = pdf_document[0]

    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)

    image_buffer = BytesIO()
    image_buffer.write(pixmap.tobytes("png"))
    image_buffer.seek(0)

    pdf_document.close()

    return image_buffer


def build_test_pdf_with_browser(html):
    """
    TinyMCE/WIRIS/MathML formulalarini to‘g‘ri chiqarish uchun
    HTML sahifani Chromium orqali PDF qiladi.
    """

    with tempfile.NamedTemporaryFile(delete=False, suffix=".html", mode="w", encoding="utf-8") as temp_html:
        temp_html.write(html)
        temp_html_path = temp_html.name

    try:
        # Windows path muammosini oldini olish uchun backslashni f-string ichida emas,
        # alohida qatorda almashtiramiz.
        temp_html_url = temp_html_path.replace("\\", "/")

        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"]
            )

            page = browser.new_page()
            page.goto(f"file:///{temp_html_url}", wait_until="networkidle")

            # MathML / image / font render bo‘lishi uchun ozgina kutamiz
            page.wait_for_timeout(700)

            pdf_bytes = page.pdf(
                format="A4",
                print_background=True,
                margin={
                    "top": "18mm",
                    "right": "14mm",
                    "bottom": "18mm",
                    "left": "14mm",
                }
            )

            browser.close()

        buffer = BytesIO(pdf_bytes)
        buffer.seek(0)
        return buffer

    finally:
        try:
            os.remove(temp_html_path)
        except Exception:
            pass

def variant_pdf_download(request, variant_id):
    variant = get_object_or_404(TestVariant, id=variant_id)
    questions = variant.questions.all().order_by('order')
    question_count = questions.count()

    template = get_template('exams/variant_pdf.html')

    html = template.render({
        'variant': variant,
        'questions': questions,
    })

    try:
        test_pdf_buffer = build_test_pdf_with_browser(html)
    except Exception as error:
        return HttpResponse(
            f"Test PDF yaratishda xatolik yuz berdi: {error}",
            status=500
        )

    answer_sheet_buffer = build_answer_sheet_pdf(
        variant=variant,
        question_count=question_count
    )

    writer = PdfWriter()

    test_reader = PdfReader(test_pdf_buffer)
    for page in test_reader.pages:
        writer.add_page(page)

    sheet_reader = PdfReader(answer_sheet_buffer)
    for page in sheet_reader.pages:
        writer.add_page(page)

    final_pdf = BytesIO()
    writer.write(final_pdf)
    final_pdf.seek(0)

    response = HttpResponse(final_pdf.read(), content_type='application/pdf')
    filename = f"variant_{variant.variant_number}.pdf"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response


# =========================
# DOCX FUNCTIONS
# =========================

def set_section_columns(section, column_count):
    sect_pr = section._sectPr

    cols = sect_pr.xpath('./w:cols')
    if cols:
        cols_element = cols[0]
    else:
        cols_element = OxmlElement('w:cols')
        sect_pr.append(cols_element)

    cols_element.set(qn('w:num'), str(column_count))
    cols_element.set(qn('w:space'), '720')


def set_cell_border(cell, color="C33", size="8"):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()

    tc_borders = tc_pr.first_child_found_in("w:tcBorders")
    if tc_borders is None:
        tc_borders = OxmlElement('w:tcBorders')
        tc_pr.append(tc_borders)

    for edge in ('top', 'left', 'bottom', 'right'):
        tag = 'w:{}'.format(edge)
        element = tc_borders.find(qn(tag))

        if element is None:
            element = OxmlElement(tag)
            tc_borders.append(element)

        element.set(qn('w:val'), 'single')
        element.set(qn('w:sz'), size)
        element.set(qn('w:space'), '0')
        element.set(qn('w:color'), color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = tc_pr.first_child_found_in("w:shd")

    if shading is None:
        shading = OxmlElement('w:shd')
        tc_pr.append(shading)

    shading.set(qn('w:fill'), fill)


def add_text_run(paragraph, text, bold=False, italic=False, underline=False):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    run.underline = underline
    run.font.size = Pt(11)
    return run


def add_image_from_data_uri(paragraph, src):
    match = re.match(r'data:image/[^;]+;base64,(.*)', src)

    if not match:
        return

    try:
        image_data = base64.b64decode(match.group(1))
        image_stream = BytesIO(image_data)
        paragraph.add_run().add_picture(image_stream, width=Cm(5.5))
    except Exception:
        return


def add_html_inline(paragraph, html):
    if not html:
        return

    soup = BeautifulSoup(html, "html.parser")

    def process_node(node, bold=False, italic=False, underline=False):
        if getattr(node, "name", None) == "img":
            src = node.get("src", "")
            add_image_from_data_uri(paragraph, src)
            return

        if getattr(node, "name", None) in ["strong", "b"]:
            bold = True

        if getattr(node, "name", None) in ["em", "i"]:
            italic = True

        if getattr(node, "name", None) == "u":
            underline = True

        if getattr(node, "name", None) in ["br"]:
            paragraph.add_run().add_break()
            return

        if isinstance(node, str):
            clean_text = node.replace("\n", " ").strip()
            if clean_text:
                add_text_run(paragraph, clean_text + " ", bold=bold, italic=italic, underline=underline)
            return

        for child in getattr(node, "children", []):
            process_node(child, bold=bold, italic=italic, underline=underline)

    for child in soup.children:
        process_node(child)


def add_question_to_docx(document, question):
    p = document.add_paragraph()
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.space_before = Pt(0)

    number_run = p.add_run(f"{question.order}. ")
    number_run.bold = True
    number_run.font.size = Pt(11)

    add_html_inline(p, question.text)

    options = [
        ("A)", question.option_a),
        ("B)", question.option_b),
        ("C)", question.option_c),
        ("D)", question.option_d),
    ]

    for label, option_html in options:
        option_p = document.add_paragraph()
        option_p.paragraph_format.left_indent = Cm(0.35)
        option_p.paragraph_format.space_after = Pt(2)

        label_run = option_p.add_run(label + " ")
        label_run.bold = True
        label_run.font.size = Pt(11)

        add_html_inline(option_p, option_html)


def add_answer_sheet_to_docx(document, variant, question_count):
    section = document.add_section(WD_SECTION.NEW_PAGE)
    set_section_columns(section, 1)

    section.top_margin = Cm(0.8)
    section.bottom_margin = Cm(0.8)
    section.left_margin = Cm(0.8)
    section.right_margin = Cm(0.8)

    image_buffer = build_answer_sheet_image(
        variant=variant,
        question_count=question_count
    )

    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)

    run = paragraph.add_run()
    run.add_picture(image_buffer, width=Cm(19.0))


def variant_docx_download(request, variant_id):
    variant = get_object_or_404(TestVariant, id=variant_id)
    questions = variant.questions.all().order_by('order')
    question_count = questions.count()

    document = Document()

    section = document.sections[0]
    section.top_margin = Cm(1.4)
    section.bottom_margin = Cm(1.4)
    section.left_margin = Cm(1.2)
    section.right_margin = Cm(1.2)

    set_section_columns(section, 2)

    style = document.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(11)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    if variant.generated_test.question_set:
        title_text = variant.generated_test.question_set.title
    else:
        title_text = variant.generated_test.title

    title_run = title.add_run(title_text)
    title_run.bold = True
    title_run.font.size = Pt(14)

    variant_p = document.add_paragraph()
    variant_p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    variant_run = variant_p.add_run(f"Variant {variant.variant_number}")
    variant_run.bold = True
    variant_run.font.size = Pt(13)

    for question in questions:
        add_question_to_docx(document, question)

    add_answer_sheet_to_docx(
        document=document,
        variant=variant,
        question_count=question_count
    )

    output = BytesIO()
    document.save(output)
    output.seek(0)

    response = HttpResponse(
        output.read(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )

    filename = f"variant_{variant.variant_number}.docx"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    return response

def clean_cell_text(text):
    if not text:
        return ""

    return " ".join(text.replace("\n", " ").split()).strip()


def normalize_correct_answer(value):
    value = clean_cell_text(value).upper()

    if value in ["A", "A)", "А", "А)"]:
        return "A"

    if value in ["B", "B)", "Б", "Б)"]:
        return "B"

    if value in ["C", "C)", "С", "С)"]:
        return "C"

    if value in ["D", "D)", "Д", "Д)"]:
        return "D"

    return ""


def cell_to_html(cell):
    """
    Word cell ichidagi matnni HTMLga aylantiradi.
    Hozircha:
    - oddiy text
    - bold/italic/underline basic format
    - line break
    qo‘llab-quvvatlanadi.

    Murakkab Word equation OMML bu bosqichda to‘liq olinmaydi.
    """
    parts = []

    for paragraph in cell.paragraphs:
        paragraph_parts = []

        for run in paragraph.runs:
            text = run.text

            if not text:
                continue

            text = (
                text.replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
            )

            if run.bold:
                text = f"<strong>{text}</strong>"

            if run.italic:
                text = f"<em>{text}</em>"

            if run.underline:
                text = f"<u>{text}</u>"

            paragraph_parts.append(text)

        paragraph_html = "".join(paragraph_parts).strip()

        if paragraph_html:
            parts.append(f"<p>{paragraph_html}</p>")

    return "".join(parts).strip()


def parse_questions_from_docx(file_path):
    document = Document(file_path)

    if not document.tables:
        raise ValueError("Word fayl ichida jadval topilmadi.")

    table = document.tables[0]

    if len(table.rows) < 2:
        raise ValueError("Jadvalda savollar yo‘q. Kamida header va 1 ta savol bo‘lishi kerak.")

    questions_data = []

    for row_index, row in enumerate(table.rows[1:], start=2):
        cells = row.cells

        if len(cells) < 6:
            continue

        question_html = cell_to_html(cells[0])
        option_a_html = cell_to_html(cells[1])
        option_b_html = cell_to_html(cells[2])
        option_c_html = cell_to_html(cells[3])
        option_d_html = cell_to_html(cells[4])
        correct_answer = normalize_correct_answer(cells[5].text)

        question_plain = clean_cell_text(cells[0].text)
        option_a_plain = clean_cell_text(cells[1].text)
        option_b_plain = clean_cell_text(cells[2].text)
        option_c_plain = clean_cell_text(cells[3].text)
        option_d_plain = clean_cell_text(cells[4].text)

        empty_row = (
            not question_plain
            and not option_a_plain
            and not option_b_plain
            and not option_c_plain
            and not option_d_plain
        )

        if empty_row:
            continue

        if not question_plain:
            raise ValueError(f"{row_index}-qatorda savol matni bo‘sh.")

        if not option_a_plain:
            raise ValueError(f"{row_index}-qatorda A javob bo‘sh.")

        if not option_b_plain:
            raise ValueError(f"{row_index}-qatorda B javob bo‘sh.")

        if not option_c_plain:
            raise ValueError(f"{row_index}-qatorda C javob bo‘sh.")

        if not option_d_plain:
            raise ValueError(f"{row_index}-qatorda D javob bo‘sh.")

        if correct_answer not in ["A", "B", "C", "D"]:
            raise ValueError(
                f"{row_index}-qatorda to‘g‘ri javob noto‘g‘ri. Faqat A, B, C yoki D bo‘lishi kerak."
            )

        questions_data.append({
            "text": question_html or f"<p>{question_plain}</p>",
            "option_a": option_a_html or f"<p>{option_a_plain}</p>",
            "option_b": option_b_html or f"<p>{option_b_plain}</p>",
            "option_c": option_c_html or f"<p>{option_c_plain}</p>",
            "option_d": option_d_html or f"<p>{option_d_plain}</p>",
            "correct_answer": correct_answer,
        })

    if not questions_data:
        raise ValueError("Word fayldan savollar o‘qilmadi.")

    return questions_data


def question_set_import_word(request):
    if request.method == "POST":
        form = WordImportForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["word_file"]

            if not uploaded_file.name.lower().endswith(".docx"):
                messages.error(request, "Faqat .docx formatdagi Word fayl yuklang.")
                return render(request, "exams/question_set_import_word.html", {"form": form})

            suffix = ".docx"

            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
                for chunk in uploaded_file.chunks():
                    temp_file.write(chunk)

                temp_path = temp_file.name

            try:
                questions_data = parse_questions_from_docx(temp_path)

                question_set = QuestionSet.objects.create(
                    title=form.cleaned_data["title"],
                    subject=form.cleaned_data["subject"],
                    grade=4,
                )

                for item in questions_data:
                    Question.objects.create(
                        question_set=question_set,
                        subject=question_set.subject,
                        grade=question_set.grade,
                        text=item["text"],
                        option_a=item["option_a"],
                        option_b=item["option_b"],
                        option_c=item["option_c"],
                        option_d=item["option_d"],
                        correct_answer=item["correct_answer"],
                    )

                messages.success(
                    request,
                    f"Word fayldan {len(questions_data)} ta savol import qilindi."
                )

                return redirect("question_set_detail", question_set_id=question_set.id)

            except ValueError as error:
                messages.error(request, str(error))

            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)

    else:
        form = WordImportForm()

    return render(
        request,
        "exams/question_set_import_word.html",
        {
            "form": form,
        }
    )

def build_standalone_answer_sheet_docx(variant_number, question_count, id_number=None, student_full_name=None):
    """
    Alohida bitta titul/javoblar varaqasini Word fayl sifatida yaratadi.

    Agar variant_number berilsa:
        4 -> 004 avtomatik bo‘yaladi.

    Agar variant_number bo‘sh bo‘lsa:
        variant raqami bo‘yalmaydi, o‘quvchi qo‘lda belgilaydi.
    """

    document = Document()

    section = document.sections[0]
    section.top_margin = Cm(0.8)
    section.bottom_margin = Cm(0.8)
    section.left_margin = Cm(0.8)
    section.right_margin = Cm(0.8)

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

    output = BytesIO()
    document.save(output)
    output.seek(0)

    return output

def answer_sheet_create(request):
    """
    Alohida titul/javoblar varaqasi yaratish sahifasi.

    Variant raqami ixtiyoriy:
    - kiritilsa, avtomatik bo‘yaladi;
    - bo‘sh qoldirilsa, o‘quvchi qo‘lda bo‘yaydi.
    """

    if request.method == "POST":
        form = AnswerSheetGeneratorForm(request.POST)

        if form.is_valid():
            variant_number = form.cleaned_data.get("variant_number")
            question_count = form.cleaned_data["question_count"]

            docx_buffer = build_standalone_answer_sheet_docx(
                variant_number=variant_number,
                question_count=question_count,
            )

            response = HttpResponse(
                docx_buffer.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )

            if variant_number:
                filename = f"titul_varaq_variant_{variant_number:03d}_{question_count}_savol.docx"
            else:
                filename = f"titul_varaq_blank_variant_{question_count}_savol.docx"

            response["Content-Disposition"] = f'attachment; filename="{filename}"'

            return response

    else:
        form = AnswerSheetGeneratorForm()

    return render(
        request,
        "exams/answer_sheet_create.html",
        {
            "form": form,
        }
    )