from django.http import HttpResponse
from types import SimpleNamespace

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from exams.views import build_answer_sheet_pdf, build_standalone_answer_sheet_docx


def parse_optional_int(value, field_name):
    if value in [None, ""]:
        return None

    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} noto‘g‘ri kiritildi.")


def parse_required_int(value, field_name):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} noto‘g‘ri kiritildi.")


def clean_student_full_name(value):
    return " ".join(str(value or "").split())


def safe_filename_part(value):
    value = clean_student_full_name(value)

    if not value:
        return ""

    allowed = []

    for char in value:
        if char.isalnum():
            allowed.append(char)
        elif char in [" ", "_", "-", "."]:
            allowed.append("_")

    cleaned = "".join(allowed).strip("_")

    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")

    return cleaned[:50]


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def answer_sheet_create_api(request):
    """
    Titul/javob varaqasini DOCX ko‘rinishida qaytaradi.

    GET ham, POST ham ishlaydi:
    - Browser/Desktop download uchun GET qulay.
    - React blob kerak bo‘lsa POST ham saqlangan.

    id_number bo‘sh bo‘lsa, ID bloki bo‘sh qoladi va o‘quvchi qo‘lda belgilaydi.
    """

    data = request.query_params if request.method == "GET" else request.data

    raw_question_count = data.get("question_count")
    raw_variant_number = data.get("variant_number")
    raw_id_number = data.get("id_number")
    student_full_name = clean_student_full_name(data.get("student_full_name"))
    output_format = str(data.get("format") or "docx").strip().lower()
    if output_format not in {"docx", "pdf"}:
        return Response({"detail": "Fayl turi Word yoki PDF bo‘lishi kerak."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        question_count = parse_required_int(raw_question_count, "Savollar soni")
        variant_number = parse_optional_int(raw_variant_number, "Variant raqami")
        id_number = parse_optional_int(raw_id_number, "ID raqami")
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    if question_count < 1 or question_count > 90:
        return Response(
            {"detail": "Savollar soni 1 dan 90 gacha bo‘lishi kerak."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if variant_number is not None and (variant_number < 1 or variant_number > 999):
        return Response(
            {"detail": "Variant raqami 1 dan 999 gacha bo‘lishi kerak."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if id_number is not None and (id_number < 0 or id_number > 9999):
        return Response(
            {"detail": "ID raqami 0 dan 9999 gacha bo‘lishi kerak."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # ID ixtiyoriy: kiritilmasa, varaqdagi ID bloki bo‘sh qoladi.
    effective_id_number = id_number

    if output_format == "pdf":
        output_buffer = build_answer_sheet_pdf(
            variant=SimpleNamespace(variant_number=variant_number),
            question_count=question_count,
            id_number=effective_id_number,
            student_full_name=student_full_name,
        )
    else:
        output_buffer = build_standalone_answer_sheet_docx(
            variant_number=variant_number,
            question_count=question_count,
            id_number=effective_id_number,
            student_full_name=student_full_name,
        )

    filename_parts = ["titul_varaq"]

    if variant_number:
        filename_parts.append(f"variant_{variant_number:03d}")
    else:
        filename_parts.append("blank_variant")

    if effective_id_number is not None:
        filename_parts.append(f"id_{effective_id_number:04d}")

    safe_student_name = safe_filename_part(student_full_name)

    if safe_student_name:
        filename_parts.append(safe_student_name)

    filename_parts.append(f"{question_count}_savol")
    extension = ".pdf" if output_format == "pdf" else ".docx"
    filename = "_".join(filename_parts) + extension

    response = HttpResponse(
        output_buffer.getvalue(),
        content_type="application/pdf" if output_format == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Access-Control-Expose-Headers"] = "Content-Disposition"

    return response
