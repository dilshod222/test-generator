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
from .models import QuestionSet, Question, GeneratedTest, TestVariant
from .services import (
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

ANSWER_SHEET_LEFT_RATIO = 0.70
ANSWER_SHEET_RIGHT_RATIO = 0.30
ANSWER_SHEET_MAX_COLUMNS = 2
ANSWER_SHEET_COLUMN_SIZE = 30


def make_answer_sheet_columns(question_count, column_size=ANSWER_SHEET_COLUMN_SIZE, max_columns=ANSWER_SHEET_MAX_COLUMNS):
    """
    1-30 -> 1-column
    31-60 -> 2-column
    60 dan oshsa, qolgan savollar 2-column ichida zichroq joylashadi.
    """
    numbers = list(range(1, question_count + 1))
    columns = []

    for start in range(0, len(numbers), column_size):
        columns.append(numbers[start:start + column_size])

    if len(columns) > max_columns:
        first_columns = columns[:max_columns - 1]
        last_column = []

        for extra_column in columns[max_columns - 1:]:
            last_column.extend(extra_column)

        columns = first_columns + [last_column]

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
        c.circle(x, y, radius * 0.58, stroke=0, fill=1)

    c.setFillColor(text_color)
    c.setFont(font_name, font_size)
    c.drawCentredString(x, y - 2.4, str(label))


def draw_student_box(c, x, y_top, width, height, label, red):
    y_bottom = y_top - height

    c.setStrokeColor(red)
    c.setLineWidth(1.2)
    c.line(x, y_bottom, x + width, y_bottom)

    c.setFillColor(red)
    c.setFont("Helvetica", 8)
    c.drawCentredString(x + width / 2, y_top - 12, label)

    return y_bottom

def build_answer_sheet_pdf(variant, question_count):
    """
    Eski chiroyli titul varaq dizayni:
    - chap tomonda javoblar;
    - 1–30 bitta ustun, 31–60 ikkinchi ustun;
    - o‘ng tomonda variant raqami;
    - variant raqami bo‘lsa avtomatik bo‘yaladi;
    - variant raqami bo‘lmasa o‘quvchi qo‘lda bo‘yaydi;
    - Familiya / Ism / Sinf / Guruh joylari keng va tartibli.
    """

    buffer = BytesIO()

    page_width, page_height = A4
    c = canvas.Canvas(buffer, pagesize=A4)

    red = colors.Color(0.78, 0.12, 0.12)
    blue_fill = colors.Color(0.10, 0.16, 0.52)

    # Variant raqami ixtiyoriy.
    variant_number_raw = getattr(variant, "variant_number", None)

    auto_mark_variant = False
    variant_digits = None

    if variant_number_raw not in [None, ""]:
        try:
            variant_number_int = int(variant_number_raw)

            if variant_number_int > 0:
                auto_mark_variant = True
                variant_digits = f"{variant_number_int % 1000:03d}"

        except Exception:
            auto_mark_variant = False
            variant_digits = None

    margin = 26
    top = page_height - 24
    bottom = 24

    # =========================
    # TITLE
    # =========================
    c.setStrokeColor(red)
    c.setFillColor(red)

    c.setFont("Helvetica-Bold", 17)
    c.drawCentredString(page_width / 2, top - 2, "JAVOBLAR VARAQASI")

    c.setFont("Helvetica", 8.5)
    c.drawCentredString(page_width / 2, top - 16, "Titul varaq / Answer sheet")

    # =========================
    # MAIN SHEET FRAME
    # =========================
    sheet_top = top - 34
    sheet_bottom = bottom
    sheet_height = sheet_top - sheet_bottom

    left_x = margin
    right_x = page_width - margin
    main_width = right_x - left_x

    # Eski chiroyli nisbat: chap qism keng, o‘ng panel yetarli joyli.
    left_width = main_width * 0.72
    right_width = main_width * 0.28

    left_zone_x = left_x
    right_zone_x = left_x + left_width

    c.setStrokeColor(red)
    c.setLineWidth(1.6)

    c.rect(left_x, sheet_bottom, main_width, sheet_height, stroke=1, fill=0)
    c.line(right_zone_x, sheet_bottom, right_zone_x, sheet_top)

    # Yuqoridagi bo‘sh header qatori
    top_blank_h = 18
    c.line(left_x, sheet_top - top_blank_h, right_x, sheet_top - top_blank_h)

    # =========================
    # LEFT SIDE — ANSWERS
    # =========================
    columns = make_answer_sheet_columns(
        question_count,
        column_size=30,
        max_columns=2,
    )

    if not columns:
        columns = [[]]

    col_count = len(columns)
    col_width = left_width / col_count

    instruction_height = 24
    answer_area_top = sheet_top - top_blank_h
    answer_area_bottom = sheet_bottom + instruction_height
    answer_area_height = answer_area_top - answer_area_bottom

    c.line(
        left_zone_x,
        sheet_bottom + instruction_height,
        right_zone_x,
        sheet_bottom + instruction_height,
    )

    c.setFont("Helvetica", 7.5)
    c.setFillColor(red)
    c.drawCentredString(
        left_zone_x + left_width / 2,
        sheet_bottom + 8,
        "Har bir savol uchun faqat bitta javobni to‘liq bo‘yang."
    )

    for col_index, column_numbers in enumerate(columns):
        col_x = left_zone_x + col_index * col_width

        if col_index > 0:
            c.line(col_x, answer_area_bottom, col_x, answer_area_top)

        row_count = max(len(column_numbers), 1)
        available_height = answer_area_height - 10
        row_gap = min(18, available_height / row_count)

        start_y = answer_area_top - 15

        for row_index, number in enumerate(column_numbers):
            y = start_y - row_index * row_gap

            c.setFillColor(red)
            c.setFont("Helvetica-Bold", 8)
            c.drawRightString(col_x + 20, y - 3, str(number))

            bubble_start_x = col_x + 36
            bubble_gap = 22

            draw_bubble(
                c,
                bubble_start_x,
                y,
                "A",
                radius=6.8,
                stroke_color=red,
                line_width=1.1,
            )

            draw_bubble(
                c,
                bubble_start_x + bubble_gap,
                y,
                "B",
                radius=6.8,
                stroke_color=red,
                line_width=1.1,
            )

            draw_bubble(
                c,
                bubble_start_x + bubble_gap * 2,
                y,
                "C",
                radius=6.8,
                stroke_color=red,
                line_width=1.1,
            )

            draw_bubble(
                c,
                bubble_start_x + bubble_gap * 3,
                y,
                "D",
                radius=6.8,
                stroke_color=red,
                line_width=1.1,
            )

    # =========================
    # RIGHT SIDE — VARIANT NUMBER
    # =========================
    rx = right_zone_x
    rw = right_width

    variant_top = sheet_top - top_blank_h

    # Muhim tuzatish:
    # Oldingi versiyada bu blok pastdan siqilib qolgan edi.
    # Endi grid 0–9 raqamlarni to‘liq sig‘diradi.
    variant_section_height = 305
    variant_bottom = variant_top - variant_section_height

    c.setStrokeColor(red)
    c.setLineWidth(1.4)
    c.line(rx, variant_bottom, rx + rw, variant_bottom)

    c.setFillColor(red)
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(rx + rw / 2, variant_top - 18, "Variant raqami")

    grid_left = rx + 12
    grid_right = rx + rw - 12
    grid_width = grid_right - grid_left
    digit_col_width = grid_width / 3

    grid_top = variant_top - 42

    # Grid pastki chizig‘i 9-raqamdan pastda turadi.
    grid_bottom = variant_bottom + 48

    c.setLineWidth(1.0)
    c.rect(
        grid_left,
        grid_bottom,
        grid_width,
        grid_top - grid_bottom,
        stroke=1,
        fill=0,
    )

    header_y = grid_top - 18
    c.line(grid_left, header_y, grid_right, header_y)

    for i in range(1, 3):
        x = grid_left + digit_col_width * i
        c.line(x, grid_bottom, x, grid_top)

    c.setFont("Helvetica-Bold", 7)
    c.setFillColor(red)
    c.drawCentredString(grid_left + digit_col_width * 0.5, grid_top - 12, "Yuzlik")
    c.drawCentredString(grid_left + digit_col_width * 1.5, grid_top - 12, "O‘nlik")
    c.drawCentredString(grid_left + digit_col_width * 2.5, grid_top - 12, "Birlik")

    row_start_y = header_y - 16
    row_gap = 18

    if auto_mark_variant and variant_digits:
        selected_digits = [
            int(variant_digits[0]),
            int(variant_digits[1]),
            int(variant_digits[2]),
        ]
    else:
        selected_digits = [None, None, None]

    for digit in range(10):
        y = row_start_y - digit * row_gap

        draw_bubble(
            c,
            grid_left + digit_col_width * 0.5,
            y,
            digit,
            radius=6.4,
            stroke_color=red,
            fill_inner=(digit == selected_digits[0]),
            inner_fill_color=blue_fill,
            line_width=1.1,
        )

        draw_bubble(
            c,
            grid_left + digit_col_width * 1.5,
            y,
            digit,
            radius=6.4,
            stroke_color=red,
            fill_inner=(digit == selected_digits[1]),
            inner_fill_color=blue_fill,
            line_width=1.1,
        )

        draw_bubble(
            c,
            grid_left + digit_col_width * 2.5,
            y,
            digit,
            radius=6.4,
            stroke_color=red,
            fill_inner=(digit == selected_digits[2]),
            inner_fill_color=blue_fill,
            line_width=1.1,
        )

    c.setFont("Helvetica", 7)
    c.setFillColor(red)

    if auto_mark_variant and variant_digits:
        variant_note = f"Ushbu varaq uchun {variant_digits} belgilangan"
    else:
        variant_note = "Variant raqamini qo‘lda bo‘yang"

    # Izoh grid pastida, alohida joyda turadi.
    c.drawCentredString(
        rx + rw / 2,
        variant_bottom + 18,
        variant_note,
    )

    # =========================
    # STUDENT INFO AREA
    # =========================
    info_top = variant_bottom

    info_title_h = 40
    name_box_h = 62
    small_box_h = 54

    c.setStrokeColor(red)
    c.setLineWidth(1.4)
    c.line(rx, info_top - info_title_h, rx + rw, info_top - info_title_h)

    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(rx + rw / 2, info_top - 16, "O‘quvchi tomonidan")
    c.drawCentredString(rx + rw / 2, info_top - 30, "to‘ldiriladi")

    y_top = info_top - info_title_h

    y_top = draw_student_box(
        c=c,
        x=rx,
        y_top=y_top,
        width=rw,
        height=name_box_h,
        label="Familiya",
        red=red,
    )

    y_top = draw_student_box(
        c=c,
        x=rx,
        y_top=y_top,
        width=rw,
        height=name_box_h,
        label="Ism",
        red=red,
    )

    y_top = draw_student_box(
        c=c,
        x=rx,
        y_top=y_top,
        width=rw,
        height=small_box_h,
        label="Sinf",
        red=red,
    )

    y_top = draw_student_box(
        c=c,
        x=rx,
        y_top=y_top,
        width=rw,
        height=small_box_h,
        label="Guruh",
        red=red,
    )

    c.showPage()
    c.save()

    buffer.seek(0)
    return buffer


def build_answer_sheet_image(variant, question_count):
    """
    PDF answer sheet'ni PNG rasmga aylantiradi.
    Variant raqami PDF chizilayotgan paytda avtomatik bo'yaladi.
    """
    pdf_buffer = build_answer_sheet_pdf(
        variant=variant,
        question_count=question_count,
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

def build_standalone_answer_sheet_docx(variant_number, question_count):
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