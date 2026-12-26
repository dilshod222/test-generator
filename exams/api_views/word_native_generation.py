import os
import random
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from docx import Document
from openpyxl import load_workbook

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from exams.models import WordNativeTest, WordNativeVariant
from exams.services.monitoring import resolve_monitoring
from exams.services.word_native_zip_builder import prebuild_combined_questions_pdf
from exams.services.word_file_converter import (
    ensure_test_source_file,
    prepare_uploaded_test_file,
    save_uploaded_test_file_to_temp,
)
from exams.web_views.word_native import (
    build_variant_docx,
    clean_text,
    native_test_paper_title,
    parse_native_questions_from_docx,
)
from api.serializers import WordNativeTestSerializer


def parse_bool(value, default=False):
    if value is None:
        return default

    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in ["true", "1", "yes", "on"]


def safe_positive_int(value, default=1):
    try:
        number = int(value)
    except Exception:
        return default

    return number if number > 0 else default


def word_native_test_has_owner_field():
    return any(field.name == "owner" for field in WordNativeTest._meta.fields)


def get_default_api_user():
    User = get_user_model()

    user, created = User.objects.get_or_create(
        username="api_user",
        defaults={
            "email": "api_user@example.com",
            "is_active": True,
        },
    )

    if created:
        user.set_unusable_password()
        user.save()

    return user


def build_native_test_create_kwargs(request, title, subject, original_file, variant_count, shuffle_questions, shuffle_options, include_answer_sheet, monitoring=None):
    create_kwargs = {
        "title": title,
        "subject": subject,
        "original_file": original_file,
        "variant_count": variant_count,
        "shuffle_questions": shuffle_questions,
        "shuffle_options": shuffle_options,
        "include_answer_sheet": include_answer_sheet,
    }
    if monitoring is not None:
        create_kwargs["monitoring"] = monitoring

    if word_native_test_has_owner_field():
        if request.user and request.user.is_authenticated:
            create_kwargs["owner"] = request.user
        else:
            create_kwargs["owner"] = get_default_api_user()

    return create_kwargs


def validate_common_payload(request):
    title = str(request.data.get("title", "")).strip()
    subject = str(request.data.get("subject", "")).strip()
    variant_count = safe_positive_int(request.data.get("variant_count", 1), default=1)

    shuffle_questions = parse_bool(
        request.data.get("shuffle_questions"),
        default=True,
    )

    shuffle_options = parse_bool(
        request.data.get("shuffle_options"),
        default=True,
    )

    include_answer_sheet = parse_bool(
        request.data.get("include_answer_sheet"),
        default=True,
    )

    try:
        monitoring = resolve_monitoring(request.data.get("monitoring_id"))
    except ValueError as error:
        return None, Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    if not title:
        return None, Response(
            {"detail": "Test nomi kiritilmadi."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return {
        "title": title,
        "subject": subject,
        "variant_count": variant_count,
        "shuffle_questions": shuffle_questions,
        "shuffle_options": shuffle_options,
        "include_answer_sheet": include_answer_sheet,
        "monitoring": monitoring,
    }, None


def get_requested_question_count(request):
    use_custom = parse_bool(
        request.data.get("use_custom_question_count"),
        default=False,
    )

    if not use_custom:
        return None

    raw_value = (
        request.data.get("selected_question_count")
        or request.data.get("question_count_limit")
        or request.data.get("question_count")
    )

    try:
        question_count = int(raw_value)
    except Exception:
        raise ValueError("Savollar soni noto'g'ri kiritildi. Iltimos, musbat butun son kiriting.")

    if question_count <= 0:
        raise ValueError("Savollar soni 1 dan katta bo'lishi kerak.")

    return question_count


def ensure_docx_file(uploaded_file, field_label="Word fayl"):
    return ensure_test_source_file(uploaded_file, field_label=field_label)


def save_uploaded_file_to_temp(uploaded_file, temp_dir, index):
    return save_uploaded_test_file_to_temp(
        uploaded_file,
        temp_dir,
        index=index,
        field_label=f"{index}-Word baza",
    )


def save_variant_records(native_test, variant_question_sets, student_rows=None, all_questions=None):
    from exams.services.word_answer_keys import prepare_questions
    prepare_questions(native_test, all_questions if all_questions is not None else [q for group in variant_question_sets for q in group])
    native_test.variants.all().delete()

    student_rows = student_rows or []
    last_question_count = 0

    for variant_number, questions in enumerate(variant_question_sets, start=1):
        student = None

        if variant_number <= len(student_rows):
            student = student_rows[variant_number - 1]

        student_id_number = None
        student_full_name = ""

        if student:
            student_id_number = student.get("id_number")
            student_full_name = student.get("full_name", "")

        docx_buffer, answer_rows = build_variant_docx(
            title=native_test_paper_title(native_test),
            variant_number=variant_number,
            questions=questions,
            shuffle_questions=native_test.shuffle_questions,
            shuffle_options=native_test.shuffle_options,
            include_answer_sheet=native_test.include_answer_sheet,
            id_number=student_id_number,
            student_full_name=student_full_name,
        )

        answer_key = {
            str(row["question_number"]): row["correct_answer"]
            for row in answer_rows
        }

        variant_create_kwargs = {
            "native_test": native_test,
            "variant_number": variant_number,
            "answer_key": answer_key,
            "answer_rows": answer_rows,
        }

        if student_id_number is not None:
            variant_create_kwargs["student_id_number"] = student_id_number

        if student_full_name:
            variant_create_kwargs["student_full_name"] = student_full_name

        variant = WordNativeVariant.objects.create(**variant_create_kwargs)

        if student_id_number:
            filename = (
                f"native_test_{native_test.id}_"
                f"id_{student_id_number:04d}_"
                f"variant_{variant_number}.docx"
            )
        else:
            filename = f"native_test_{native_test.id}_variant_{variant_number}.docx"

        variant.docx_file.save(
            filename,
            ContentFile(docx_buffer.getvalue()),
            save=True,
        )

        last_question_count = len(questions)

    native_test.question_count = last_question_count
    native_test.save(update_fields=["question_count", "updated_at"])



def build_test_bank_question_sets(questions, variant_count, selected_question_count):
    total_questions = len(questions)

    if total_questions <= 0:
        raise ValueError("Yuklangan fayldan savollar o‘qilmadi. Word/PDF formatini tekshiring.")

    if selected_question_count is None:
        selected_question_count = total_questions

    if selected_question_count > total_questions:
        raise ValueError(
            "Uzr, yuklangan Worddagi savollar soni va siz kiritgan savollar soni mos kelmadi. "
            f"Faylda {total_questions} ta savol bor, siz {selected_question_count} ta savol so‘radingiz."
        )

    variant_question_sets = []

    for _ in range(variant_count):
        if selected_question_count < total_questions:
            selected_questions = random.sample(questions, selected_question_count)
        else:
            selected_questions = list(questions)

        variant_question_sets.append(selected_questions)

    return variant_question_sets


def build_question_bases_sets(base_pools, variant_count, selected_question_count):
    base_count = len(base_pools)

    if base_count <= 0:
        raise ValueError("Baza fayllari topilmadi yoki ulardan savollar o‘qilmadi.")

    if selected_question_count is None:
        selected_question_count = base_count

    if selected_question_count > base_count:
        raise ValueError(
            "Yuklangan baza fayllari soni va siz kiritgan savollar soni mos kelmadi. "
            f"Har bir variant ichida baza takrorlanmasligi uchun {selected_question_count} ta savolga "
            f"kamida {selected_question_count} ta baza fayli kerak. Hozir {base_count} ta baza yuklangan."
        )

    variant_question_sets = []

    for _ in range(variant_count):
        selected_bases = random.sample(base_pools, selected_question_count)
        selected_questions = []

        for base in selected_bases:
            selected_questions.append(random.choice(base["questions"]))

        variant_question_sets.append(selected_questions)

    return variant_question_sets


def normalize_student_id(value, row_number):
    text = clean_text(str(value or ""))

    if not text:
        raise ValueError(f"{row_number}-qatorda ID raqami bo‘sh.")

    text = text.replace(" ", "")

    if text.endswith(".0"):
        text = text[:-2]

    if not text.isdigit():
        raise ValueError(f"{row_number}-qatorda ID raqami noto‘g‘ri: {value}")

    number = int(text)

    if number < 1 or number > 9999:
        raise ValueError(f"{row_number}-qatorda ID raqami 1 dan 9999 gacha bo‘lishi kerak.")

    return number


def normalize_student_full_name(value, row_number):
    full_name = clean_text(str(value or ""))

    if not full_name:
        raise ValueError(f"{row_number}-qatorda ism va familiya bo‘sh.")

    return full_name


def looks_like_students_header(id_value, name_value):
    id_text = clean_text(str(id_value or "")).lower().replace(" ", "")
    name_text = clean_text(str(name_value or "")).lower().replace(" ", "")

    return (
        id_text in ["id", "idraqami", "raqam", "oquvchiid", "o‘quvchiid"]
        or "familiya" in name_text
        or "ism" in name_text
        or "fish" in name_text
    )


def parse_students_from_table_rows(rows):
    students = []
    seen_ids = set()

    for row_index, row_values in enumerate(rows, start=1):
        if len(row_values) < 3:
            continue

        id_value = row_values[1]
        name_value = row_values[2]

        is_empty = not clean_text(str(id_value or "")) and not clean_text(str(name_value or ""))

        if is_empty:
            continue

        if not students and looks_like_students_header(id_value, name_value):
            continue

        id_number = normalize_student_id(id_value, row_index)
        full_name = normalize_student_full_name(name_value, row_index)

        if id_number in seen_ids:
            raise ValueError(f"ID {id_number:04d} bazada takrorlangan.")

        seen_ids.add(id_number)

        students.append({
            "order": len(students) + 1,
            "id_number": id_number,
            "full_name": full_name,
        })

    if not students:
        raise ValueError("O‘quvchilar bazasidan ma'lumot o‘qilmadi. 1-ustun T/R, 2-ustun ID, 3-ustun Familiya Ism bo‘lishi kerak.")

    return students


def parse_students_from_xlsx(uploaded_file):
    uploaded_file.seek(0)
    workbook = load_workbook(uploaded_file, data_only=True)
    sheet = workbook.active

    rows = []

    for row in sheet.iter_rows(values_only=True):
        rows.append(list(row or []))

    return parse_students_from_table_rows(rows)


def parse_students_from_docx(uploaded_file):
    uploaded_file.seek(0)
    document = Document(uploaded_file)

    if not document.tables:
        raise ValueError("Word o‘quvchilar bazasida jadval topilmadi.")

    table = document.tables[0]
    rows = []

    for row in table.rows:
        rows.append([clean_text(cell.text) for cell in row.cells])

    return parse_students_from_table_rows(rows)


def parse_students_database_file(uploaded_file):
    if not uploaded_file:
        raise ValueError("O‘quvchilar bazasi fayli yuklanmadi.")

    file_name = uploaded_file.name.lower()

    if file_name.endswith(".xlsx"):
        return parse_students_from_xlsx(uploaded_file)

    if file_name.endswith(".docx"):
        return parse_students_from_docx(uploaded_file)

    raise ValueError("O‘quvchilar bazasi faqat .xlsx yoki .docx formatda bo‘lishi kerak.")


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_import_test_bank_api(request):
    payload, error_response = validate_common_payload(request)

    if error_response:
        return error_response

    word_file = request.FILES.get("word_file")

    try:
        word_file = prepare_uploaded_test_file(word_file, field_label="Test Word yoki PDF fayli")
        selected_question_count = get_requested_question_count(request)
    except ValueError as error:
        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    native_test = WordNativeTest.objects.create(
        **build_native_test_create_kwargs(
            request=request,
            title=payload["title"],
            subject=payload["subject"],
            original_file=word_file,
            variant_count=payload["variant_count"],
            shuffle_questions=payload["shuffle_questions"],
            shuffle_options=payload["shuffle_options"],
            include_answer_sheet=payload["include_answer_sheet"],
            monitoring=payload["monitoring"],
        )
    )

    try:
        questions = parse_native_questions_from_docx(native_test.original_file.path)

        variant_question_sets = build_test_bank_question_sets(
            questions=questions,
            variant_count=payload["variant_count"],
            selected_question_count=selected_question_count,
        )

        save_variant_records(
            native_test=native_test,
            variant_question_sets=variant_question_sets,
            all_questions=questions,
        )
        prebuild_combined_questions_pdf(native_test)

    except Exception as error:
        native_test.delete()

        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = WordNativeTestSerializer(
        native_test,
        context={"request": request},
    )

    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_import_students_api(request):
    payload, error_response = validate_common_payload(request)

    if error_response:
        return error_response

    word_file = request.FILES.get("word_file")
    students_file = request.FILES.get("students_file") or request.FILES.get("student_file")

    try:
        word_file = prepare_uploaded_test_file(word_file, field_label="Test bazasi Word yoki PDF fayli")
        students = parse_students_database_file(students_file)
        selected_question_count = get_requested_question_count(request)
    except ValueError as error:
        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    variant_count = len(students)

    native_test = WordNativeTest.objects.create(
        **build_native_test_create_kwargs(
            request=request,
            title=payload["title"],
            subject=payload["subject"],
            original_file=word_file,
            variant_count=variant_count,
            shuffle_questions=payload["shuffle_questions"],
            shuffle_options=payload["shuffle_options"],
            include_answer_sheet=payload["include_answer_sheet"],
            monitoring=payload["monitoring"],
        )
    )

    try:
        questions = parse_native_questions_from_docx(native_test.original_file.path)

        variant_question_sets = build_test_bank_question_sets(
            questions=questions,
            variant_count=variant_count,
            selected_question_count=selected_question_count,
        )

        save_variant_records(
            native_test=native_test,
            variant_question_sets=variant_question_sets,
            all_questions=questions,
            student_rows=students,
        )
        prebuild_combined_questions_pdf(native_test)

    except Exception as error:
        native_test.delete()

        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = WordNativeTestSerializer(
        native_test,
        context={"request": request},
    )

    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_import_question_bases_api(request):
    payload, error_response = validate_common_payload(request)

    if error_response:
        return error_response

    base_files = request.FILES.getlist("base_files")

    if not base_files:
        base_files = request.FILES.getlist("word_files")

    if not base_files:
        single_file = request.FILES.get("word_file")
        base_files = [single_file] if single_file else []

    if not base_files:
        return Response(
            {"detail": "Kamida bitta Word yoki PDF baza yuklang."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        selected_question_count = get_requested_question_count(request)
    except ValueError as error:
        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    native_test = None

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            base_pools = []
            first_converted_file = None

            for index, uploaded_file in enumerate(base_files, start=1):
                temp_path = save_uploaded_file_to_temp(uploaded_file, temp_dir, index)
                if index == 1:
                    with open(temp_path, "rb") as converted_source:
                        source_extension = os.path.splitext(uploaded_file.name)[1].lower()
                        saved_extension = ".pdf" if source_extension == ".pdf" else ".docx"
                        first_converted_file = ContentFile(
                            converted_source.read(),
                            name=os.path.splitext(os.path.basename(uploaded_file.name))[0] + saved_extension,
                        )
                questions = parse_native_questions_from_docx(temp_path)
                for question in questions:
                    question["source_id"] = f"{index}:{question['source_row']}"
                    question["source_file"] = f"{index}. {uploaded_file.name}"

                if not questions:
                    raise ValueError(f"{index}-baza faylidan savollar o‘qilmadi.")

                base_pools.append(
                    {
                        "index": index,
                        "file_name": uploaded_file.name,
                        "questions": questions,
                    }
                )

            variant_question_sets = build_question_bases_sets(
                base_pools=base_pools,
                variant_count=payload["variant_count"],
                selected_question_count=selected_question_count,
            )

            first_file = first_converted_file

            native_test = WordNativeTest.objects.create(
                **build_native_test_create_kwargs(
                    request=request,
                    title=payload["title"],
                    subject=payload["subject"],
                    original_file=first_file,
                    variant_count=payload["variant_count"],
                    shuffle_questions=payload["shuffle_questions"],
                    shuffle_options=payload["shuffle_options"],
                    include_answer_sheet=payload["include_answer_sheet"],
                    monitoring=payload["monitoring"],
                )
            )

            save_variant_records(
                native_test=native_test,
                variant_question_sets=variant_question_sets,
                all_questions=[q for base in base_pools for q in base["questions"]],
            )
            prebuild_combined_questions_pdf(native_test)

    except Exception as error:
        if native_test is not None:
            native_test.delete()

        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = WordNativeTestSerializer(
        native_test,
        context={"request": request},
    )

    return Response(serializer.data, status=status.HTTP_201_CREATED)
