import base64
import os
import re
from io import BytesIO

from bs4 import BeautifulSoup

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import HttpResponse
from django.template.loader import get_template

from xhtml2pdf import pisa

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors

from pypdf import PdfReader, PdfWriter

import fitz
from docx.shared import Pt, Cm, RGBColor
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from .forms import (
    QuestionSetForm,
    QuestionForm,
    GenerateFromQuestionSetForm,
    GeneratedTestEditForm,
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

def make_answer_sheet_columns(question_count, column_size=30):
    numbers = list(range(1, question_count + 1))
    columns = []

    for start in range(0, question_count, column_size):
        columns.append(numbers[start:start + column_size])

    return columns


def draw_bubble(c, x, y, label, radius=6, stroke_color=colors.red):
    c.setStrokeColor(stroke_color)
    c.setFillColor(colors.white)
    c.setLineWidth(1)
    c.circle(x, y, radius, stroke=1, fill=0)

    c.setFillColor(stroke_color)
    c.setFont("Helvetica-Bold", 7)
    text_width = c.stringWidth(str(label), "Helvetica-Bold", 7)
    c.drawString(x - text_width / 2, y - 2.4, str(label))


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
    buffer = BytesIO()

    page_width, page_height = A4
    c = canvas.Canvas(buffer, pagesize=A4)

    red = colors.Color(0.78, 0.12, 0.12)

    margin = 28
    top = page_height - 28
    bottom = 28

    c.setStrokeColor(red)
    c.setFillColor(red)

    c.setFont("Helvetica-Bold", 17)
    c.drawCentredString(page_width / 2, top - 8, "JAVOBLAR VARAQASI")

    c.setFont("Helvetica", 9)
    c.drawCentredString(page_width / 2, top - 22, "Titul varaq / Answer sheet")

    sheet_top = top - 38
    sheet_bottom = bottom
    sheet_height = sheet_top - sheet_bottom

    left_x = margin
    right_x = page_width - margin
    main_width = right_x - left_x

    left_width = main_width * 0.72
    right_width = main_width * 0.28

    left_zone_x = left_x
    right_zone_x = left_x + left_width

    c.setStrokeColor(red)
    c.setLineWidth(1.6)
    c.rect(left_x, sheet_bottom, main_width, sheet_height, stroke=1, fill=0)
    c.line(right_zone_x, sheet_bottom, right_zone_x, sheet_top)

    columns = make_answer_sheet_columns(question_count, column_size=30)
    if not columns:
        columns = [[]]

    col_count = len(columns)
    col_width = left_width / col_count

    header_height = 20
    instruction_height = 26
    answer_area_top = sheet_top
    answer_area_bottom = sheet_bottom + instruction_height
    answer_area_height = answer_area_top - answer_area_bottom

    c.line(left_zone_x, sheet_bottom + instruction_height, right_zone_x, sheet_bottom + instruction_height)
    c.setFont("Helvetica", 8)
    c.setFillColor(red)
    c.drawCentredString(
        left_zone_x + left_width / 2,
        sheet_bottom + 10,
        "Har bir savol uchun faqat bitta javobni to‘liq bo‘yang."
    )

    for col_index, column_numbers in enumerate(columns):
        col_x = left_zone_x + col_index * col_width

        if col_index > 0:
            c.line(col_x, answer_area_bottom, col_x, answer_area_top)

        c.line(col_x, answer_area_top - header_height, col_x + col_width, answer_area_top - header_height)

        row_count = max(len(column_numbers), 1)
        available_height = answer_area_height - header_height - 8
        row_gap = min(18, available_height / row_count)

        start_y = answer_area_top - header_height - 13

        for row_index, number in enumerate(column_numbers):
            y = start_y - row_index * row_gap

            c.setFillColor(red)
            c.setFont("Helvetica-Bold", 8)
            c.drawRightString(col_x + 22, y - 3, str(number))

            bubble_start_x = col_x + 38
            bubble_gap = 20

            draw_bubble(c, bubble_start_x, y, "A", radius=6, stroke_color=red)
            draw_bubble(c, bubble_start_x + bubble_gap, y, "B", radius=6, stroke_color=red)
            draw_bubble(c, bubble_start_x + bubble_gap * 2, y, "C", radius=6, stroke_color=red)
            draw_bubble(c, bubble_start_x + bubble_gap * 3, y, "D", radius=6, stroke_color=red)

    rx = right_zone_x
    rw = right_width
    right_padding = 8

    variant_section_height = 270
    variant_top = sheet_top
    variant_bottom = sheet_top - variant_section_height

    c.setStrokeColor(red)
    c.setLineWidth(1.4)
    c.line(rx, variant_bottom, rx + rw, variant_bottom)

    c.setFillColor(red)
    c.setFont("Helvetica-Bold", 12)
    c.drawCentredString(rx + rw / 2, variant_top - 18, "Variant raqami")

    grid_top = variant_top - 38
    grid_left = rx + right_padding
    grid_right = rx + rw - right_padding
    grid_width = grid_right - grid_left
    digit_col_width = grid_width / 3

    grid_bottom = variant_bottom + 34

    c.setLineWidth(1)
    c.rect(grid_left, grid_bottom, grid_width, grid_top - grid_bottom, stroke=1, fill=0)

    header_y = grid_top - 18
    c.line(grid_left, header_y, grid_right, header_y)

    for i in range(1, 3):
        x = grid_left + digit_col_width * i
        c.line(x, grid_bottom, x, grid_top)

    c.setFont("Helvetica-Bold", 7)
    c.drawCentredString(grid_left + digit_col_width * 0.5, grid_top - 12, "Yuzlik")
    c.drawCentredString(grid_left + digit_col_width * 1.5, grid_top - 12, "O‘nlik")
    c.drawCentredString(grid_left + digit_col_width * 2.5, grid_top - 12, "Birlik")

    row_start_y = header_y - 17
    row_gap = 14.8

    for digit in range(10):
        y = row_start_y - digit * row_gap

        draw_bubble(c, grid_left + digit_col_width * 0.5, y, digit, radius=5.7, stroke_color=red)
        draw_bubble(c, grid_left + digit_col_width * 1.5, y, digit, radius=5.7, stroke_color=red)
        draw_bubble(c, grid_left + digit_col_width * 2.5, y, digit, radius=5.7, stroke_color=red)

    c.setFont("Helvetica", 7)
    c.setFillColor(red)
    c.drawCentredString(rx + rw / 2, variant_bottom + 12, "Masalan 1-variant uchun 001 bo‘yaladi")

    info_top = variant_bottom
    info_title_h = 38
    box_h = 52

    c.setStrokeColor(red)
    c.setLineWidth(1.4)

    c.line(rx, info_top - info_title_h, rx + rw, info_top - info_title_h)

    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawCentredString(rx + rw / 2, info_top - 15, "O‘quvchi tomonidan")
    c.drawCentredString(rx + rw / 2, info_top - 28, "to‘ldiriladi")

    labels = ["Familiya", "Ism", "Sinf", "Guruh"]
    y_top = info_top - info_title_h

    for label in labels:
        y_top = draw_student_box(
            c=c,
            x=rx,
            y_top=y_top,
            width=rw,
            height=box_h,
            label=label,
            red=red
        )

    c.showPage()
    c.save()

    buffer.seek(0)
    return buffer


def variant_pdf_download(request, variant_id):
    variant = get_object_or_404(TestVariant, id=variant_id)
    questions = variant.questions.all().order_by('order')
    question_count = questions.count()

    template = get_template('exams/variant_pdf.html')
    html = template.render({
        'variant': variant,
        'questions': questions,
    })

    test_pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(html, dest=test_pdf_buffer)

    if pisa_status.err:
        return HttpResponse("Test PDF yaratishda xatolik yuz berdi.", status=500)

    test_pdf_buffer.seek(0)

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

def build_answer_sheet_image(variant, question_count):
    pdf_buffer = build_answer_sheet_pdf(
        variant=variant,
        question_count=question_count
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