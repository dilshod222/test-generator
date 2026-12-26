import os
import tempfile

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from django import forms
from django.http import HttpResponse
from django.shortcuts import render, get_object_or_404
from django.contrib import messages

from exams.models import GeneratedTest, TestVariant
from exams.services.omr_core import scan_answer_sheet_image


class ScanAnswerSheetForm(forms.Form):
    image = forms.ImageField(label="Javoblar varaqasi rasmi")


def grade_scanned_answers(generated_test, scan_result):
    variant_number = scan_result["variant_number"]

    if not variant_number:
        return {
            "ok": False,
            "error": "Variant raqami aniqlanmadi. Variant raqamini to‘g‘ri bo‘yaganingizni tekshiring.",
        }

    try:
        variant = generated_test.variants.get(variant_number=variant_number)
    except TestVariant.DoesNotExist:
        return {
            "ok": False,
            "error": f"{variant_number}-variant ushbu test ichida topilmadi.",
        }

    correct_map = {
        item.order: item.correct_answer
        for item in variant.questions.all().order_by("order")
    }

    student_answers = scan_result["answers"]

    rows = []
    correct_count = 0
    wrong_count = 0
    blank_count = 0
    multiple_count = 0

    for question_number in sorted(correct_map.keys()):
        student_answer = student_answers.get(question_number, "blank")
        correct_answer = correct_map[question_number]

        if student_answer == correct_answer:
            status = "correct"
            correct_count += 1
        elif student_answer == "blank":
            status = "blank"
            blank_count += 1
        elif student_answer == "multiple":
            status = "multiple"
            multiple_count += 1
        else:
            status = "wrong"
            wrong_count += 1

        rows.append({
            "question_number": question_number,
            "student_answer": student_answer,
            "correct_answer": correct_answer,
            "status": status,
        })

    total = len(correct_map)
    percent = round((correct_count / total) * 100, 2) if total else 0

    return {
        "ok": True,
        "variant": variant,
        "variant_number": variant_number,
        "total": total,
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "blank_count": blank_count,
        "multiple_count": multiple_count,
        "percent": percent,
        "rows": rows,
    }


def scan_answer_sheet_view(request, generated_test_id):
    generated_test = get_object_or_404(GeneratedTest, id=generated_test_id)

    if request.method == "POST":
        form = ScanAnswerSheetForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["image"]

            suffix = os.path.splitext(uploaded_file.name)[1] or ".jpg"

            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
                for chunk in uploaded_file.chunks():
                    temp_file.write(chunk)

                temp_path = temp_file.name

            try:
                question_count = generated_test.question_count

                scan_result = scan_answer_sheet_image(
                    image_path=temp_path,
                    question_count=question_count
                )

                grade_result = grade_scanned_answers(
                    generated_test=generated_test,
                    scan_result=scan_result
                )

                if not grade_result["ok"]:
                    messages.error(request, grade_result["error"])
                    return render(
                        request,
                        "exams/omr_scan_upload.html",
                        {
                            "form": form,
                            "generated_test": generated_test,
                        }
                    )

                request.session["last_omr_result"] = {
                    "generated_test_id": generated_test.id,
                    "variant_number": grade_result["variant_number"],
                    "total": grade_result["total"],
                    "correct_count": grade_result["correct_count"],
                    "wrong_count": grade_result["wrong_count"],
                    "blank_count": grade_result["blank_count"],
                    "multiple_count": grade_result["multiple_count"],
                    "percent": grade_result["percent"],
                    "rows": grade_result["rows"],
                }

                return render(
                    request,
                    "exams/omr_scan_result.html",
                    {
                        "generated_test": generated_test,
                        "scan_result": scan_result,
                        "grade_result": grade_result,
                    }
                )

            finally:
                if os.path.exists(temp_path):
                    os.remove(temp_path)

    else:
        form = ScanAnswerSheetForm()

    return render(
        request,
        "exams/omr_scan_upload.html",
        {
            "form": form,
            "generated_test": generated_test,
        }
    )


def scan_report_download(request, generated_test_id):
    generated_test = get_object_or_404(GeneratedTest, id=generated_test_id)
    data = request.session.get("last_omr_result")

    if not data or data.get("generated_test_id") != generated_test.id:
        return HttpResponse("Avval javoblar varaqasini skaner qiling.", status=400)

    wb = Workbook()
    ws = wb.active
    ws.title = "OMR result"

    headers = [
        "Savol",
        "O‘quvchi javobi",
        "To‘g‘ri javob",
        "Holat",
    ]

    ws.append(["Test", generated_test.title])
    ws.append(["Variant", data["variant_number"]])
    ws.append(["Jami savol", data["total"]])
    ws.append(["To‘g‘ri", data["correct_count"]])
    ws.append(["Xato", data["wrong_count"]])
    ws.append(["Bo‘sh", data["blank_count"]])
    ws.append(["Ikkita belgilangan", data["multiple_count"]])
    ws.append(["Foiz", data["percent"]])
    ws.append([])

    ws.append(headers)

    header_fill = PatternFill("solid", fgColor="D9EAF7")
    header_font = Font(bold=True)

    for cell in ws[10]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    status_labels = {
        "correct": "To‘g‘ri",
        "wrong": "Xato",
        "blank": "Bo‘sh",
        "multiple": "Ikkita belgilangan",
    }

    for row in data["rows"]:
        ws.append([
            row["question_number"],
            row["student_answer"],
            row["correct_answer"],
            status_labels.get(row["status"], row["status"]),
        ])

    for column_cells in ws.columns:
        max_length = 0
        column_letter = column_cells[0].column_letter

        for cell in column_cells:
            value = str(cell.value) if cell.value is not None else ""
            max_length = max(max_length, len(value))

        ws.column_dimensions[column_letter].width = max_length + 3

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    response["Content-Disposition"] = 'attachment; filename="omr_result.xlsx"'

    wb.save(response)

    return response