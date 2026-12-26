import base64
import re

from django.contrib.auth import get_user_model
from django.db import transaction
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from exams.services.answer_policy import normalize_key, is_full_credit
from exams.services.download_names import native_test_download_name
from exams.models import (
    WordNativeTest,
    WordNativeMonitoring,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)

from exams.web_views.word_native import (
    parse_native_questions_from_docx,
    save_variants_for_native_test,
    extract_scan_files,
    compare_detected_answers_with_key,
    build_scan_results_docx,
    build_least_worked_questions_docx,
    scan_results_download_filename,
    least_worked_questions_download_filename,
)

from exams.services.word_native_omr import process_answer_sheet_image_bytes
from exams.services.word_native_zip_builder import (
    build_combined_answer_sheets_pdf,
    build_combined_questions_pdf_from_saved_variants,
    build_enhanced_zip_from_saved_variants,
    convert_docx_items_to_pdf_bytes,
    prebuild_combined_questions_pdf,
)
from exams.services.monitoring import resolve_monitoring
from exams.services.word_file_converter import prepare_uploaded_test_file

from .serializers import (
    WordNativeTestSerializer,
    WordNativeVariantSerializer,
    WordNativeScanSessionSerializer,
    WordNativeScanResultSerializer,
)


def word_native_test_has_owner_field():
    return any(
        field.name == "owner"
        for field in WordNativeTest._meta.fields
    )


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


def get_native_test_or_404(test_id):
    return get_object_or_404(
        WordNativeTest,
        id=test_id,
    )


def get_native_variant_or_404(variant_id):
    return get_object_or_404(
        WordNativeVariant,
        id=variant_id,
    )


def get_scan_session_or_404(session_id):
    return get_object_or_404(
        WordNativeScanSession,
        id=session_id,
    )


def parse_bool(value, default=False):
    if value is None:
        return default

    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in ["true", "1", "yes", "on"]


def guess_variant_number_from_filename(file_name, native_test):
    existing_variant_numbers = set(
        native_test.variants.values_list("variant_number", flat=True)
    )

    numbers = re.findall(r"\d+", file_name or "")

    for number_text in numbers:
        number = int(number_text)

        if number in existing_variant_numbers:
            return number

    if native_test.variants.count() == 1:
        return native_test.variants.first().variant_number

    return None


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_test_list_api(request):
    tests = WordNativeTest.objects.all().order_by("-created_at")

    serializer = WordNativeTestSerializer(
        tests,
        many=True,
        context={"request": request},
    )

    return Response(serializer.data)


@api_view(["GET", "POST"])
@permission_classes([AllowAny])
def word_native_monitoring_list_api(request):
    if request.method == "POST":
        title = str(request.data.get("title", "")).strip()
        if not title:
            return Response({"detail": "Monitoring nomini kiriting."}, status=status.HTTP_400_BAD_REQUEST)
        if len(title) > 120:
            return Response({"detail": "Monitoring nomi 120 belgidan oshmasin."}, status=status.HTTP_400_BAD_REQUEST)
        monitoring = WordNativeMonitoring.objects.create(title=title)
        return Response({
            "id": monitoring.id,
            "title": monitoring.title,
            "created_at": monitoring.created_at,
            "tests_count": 0,
        }, status=status.HTTP_201_CREATED)

    items = [
        {
            "id": monitoring.id,
            "title": monitoring.title,
            "created_at": monitoring.created_at,
            "tests_count": monitoring.tests.count(),
        }
        for monitoring in WordNativeMonitoring.objects.all()
    ]
    unassigned_count = WordNativeTest.objects.filter(monitoring__isnull=True).count()
    if unassigned_count:
        items.append({
            "id": "unassigned",
            "title": "Monitoringga biriktirilmagan testlar",
            "created_at": None,
            "tests_count": unassigned_count,
            "is_unassigned": True,
        })
    return Response(items)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([AllowAny])
def word_native_monitoring_detail_api(request, monitoring_id):
    if str(monitoring_id) == "unassigned":
        if request.method != "GET":
            return Response({"detail": "Bu ro‘yxatni tahrirlab bo‘lmaydi."}, status=status.HTTP_400_BAD_REQUEST)
        monitoring = None
        tests = WordNativeTest.objects.filter(monitoring__isnull=True).order_by("-created_at")
        title = "Monitoringga biriktirilmagan testlar"
        monitoring_data = {"id": "unassigned", "title": title, "tests_count": tests.count(), "is_unassigned": True}
    else:
        monitoring = get_object_or_404(WordNativeMonitoring, pk=monitoring_id)
        tests = monitoring.tests.all().order_by("-created_at")
        monitoring_data = {
            "id": monitoring.id,
            "title": monitoring.title,
            "created_at": monitoring.created_at,
            "tests_count": tests.count(),
        }

    if request.method == "PATCH":
        title = str(request.data.get("title", "")).strip()
        if not title:
            return Response({"detail": "Monitoring nomini kiriting."}, status=status.HTTP_400_BAD_REQUEST)
        if len(title) > 120:
            return Response({"detail": "Monitoring nomi 120 belgidan oshmasin."}, status=status.HTTP_400_BAD_REQUEST)
        monitoring.title = title
        monitoring.save(update_fields=["title"])
        monitoring_data["title"] = title
        return Response(monitoring_data)

    if request.method == "DELETE":
        tests = list(monitoring.tests.prefetch_related("variants", "scan_sessions"))
        files_to_delete = []
        for native_test in tests:
            for file_field in [native_test.original_file]:
                if file_field and file_field.name:
                    files_to_delete.append((file_field.storage, file_field.name))
            for variant in native_test.variants.all():
                if variant.docx_file and variant.docx_file.name:
                    files_to_delete.append((variant.docx_file.storage, variant.docx_file.name))
            for session in native_test.scan_sessions.all():
                if session.upload_file and session.upload_file.name:
                    files_to_delete.append((session.upload_file.storage, session.upload_file.name))

        with transaction.atomic():
            for native_test in tests:
                native_test.delete()
            monitoring.delete()
            for storage, file_name in files_to_delete:
                transaction.on_commit(lambda storage=storage, file_name=file_name: storage.delete(file_name))
        return Response(status=status.HTTP_204_NO_CONTENT)

    # Kartalar ochilishi bilan eksportlarni fonda tayyorlashni boshlaymiz.
    from exams.services.word_native_zip_builder import queue_native_exports
    tests = list(tests)
    test_ids = [test.pk for test in tests]
    transaction.on_commit(lambda: queue_native_exports(test_ids))
    serialized_tests = WordNativeTestSerializer(tests, many=True, context={"request": request})
    return Response({"monitoring": monitoring_data, "tests": serialized_tests.data})


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([AllowAny])
def word_native_test_detail_api(request, test_id):
    native_test = get_native_test_or_404(test_id)

    if request.method == "GET":
        prebuild_combined_questions_pdf(native_test)
        test_serializer = WordNativeTestSerializer(
            native_test,
            context={"request": request},
        )

        variants = native_test.variants.all().order_by("variant_number")

        variant_serializer = WordNativeVariantSerializer(
            variants,
            many=True,
            context={"request": request},
        )

        return Response(
            {
                "test": test_serializer.data,
                "variants": variant_serializer.data,
            }
        )

    if request.method == "PATCH":
        title = request.data.get("title")
        subject = request.data.get("subject")
        variant_count = request.data.get("variant_count")
        shuffle_questions = request.data.get("shuffle_questions")
        shuffle_options = request.data.get("shuffle_options")
        include_answer_sheet = request.data.get("include_answer_sheet")
        monitoring_id = request.data.get("monitoring_id")

        if title is not None:
            native_test.title = str(title).strip()

        if subject is not None:
            native_test.subject = str(subject).strip()

        if monitoring_id is not None:
            try:
                native_test.monitoring = resolve_monitoring(monitoring_id)
            except ValueError as error:
                return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

        if variant_count is not None:
            try:
                native_test.variant_count = int(variant_count)
            except Exception:
                return Response(
                    {"detail": "Variantlar soni noto'g'ri."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        native_test.shuffle_questions = parse_bool(
            shuffle_questions,
            native_test.shuffle_questions,
        )

        native_test.shuffle_options = parse_bool(
            shuffle_options,
            native_test.shuffle_options,
        )

        native_test.include_answer_sheet = parse_bool(
            include_answer_sheet,
            native_test.include_answer_sheet,
        )

        native_test.save()

        try:
            questions = parse_native_questions_from_docx(
                native_test.original_file.path,
            )

            save_variants_for_native_test(
                native_test=native_test,
                questions=questions,
            )
            prebuild_combined_questions_pdf(native_test)

        except Exception as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = WordNativeTestSerializer(
            native_test,
            context={"request": request},
        )

        return Response(serializer.data)

    if request.method == "DELETE":
        native_test.delete()

        return Response(
            {"detail": "Test o'chirildi."},
            status=status.HTTP_204_NO_CONTENT,
        )


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_import_api(request):
    title = str(request.data.get("title", "")).strip()
    subject = str(request.data.get("subject", "")).strip()

    try:
        variant_count = int(request.data.get("variant_count", 1))
    except Exception:
        return Response(
            {"detail": "Variantlar soni noto'g'ri."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    shuffle_questions = parse_bool(
        request.data.get("shuffle_questions"),
        default=False,
    )

    shuffle_options = parse_bool(
        request.data.get("shuffle_options"),
        default=False,
    )

    include_answer_sheet = parse_bool(
        request.data.get("include_answer_sheet"),
        default=True,
    )

    word_file = request.FILES.get("word_file")

    if not title:
        return Response(
            {"detail": "Test nomi kiritilmadi."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not word_file:
        return Response(
            {"detail": "Word fayl yuklanmadi."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not word_file.name.lower().endswith((".docx", ".pdf")):
        return Response(
            {"detail": "Test bazasi .docx yoki matnli .pdf formatda bo‘lishi kerak."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        word_file = prepare_uploaded_test_file(word_file, field_label="Test fayli")
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    create_kwargs = {
        "title": title,
        "subject": subject,
        "original_file": word_file,
        "variant_count": variant_count,
        "shuffle_questions": shuffle_questions,
        "shuffle_options": shuffle_options,
        "include_answer_sheet": include_answer_sheet,
    }

    try:
        create_kwargs["monitoring"] = resolve_monitoring(request.data.get("monitoring_id"))
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    if word_native_test_has_owner_field():
        if request.user and request.user.is_authenticated:
            create_kwargs["owner"] = request.user
        else:
            create_kwargs["owner"] = get_default_api_user()

    native_test = WordNativeTest.objects.create(**create_kwargs)

    try:
        questions = parse_native_questions_from_docx(
            native_test.original_file.path,
        )

        save_variants_for_native_test(
            native_test=native_test,
            questions=questions,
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

    return Response(
        serializer.data,
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_zip_download_api(request, test_id):
    native_test = get_native_test_or_404(test_id)

    from django.http import FileResponse
    from exams.services.word_native_zip_builder import prepare_cached_native_zip
    try:
        path = prepare_cached_native_zip(native_test)
        archive = open(path, "rb")
    except (ValueError, OSError) as error:
        return Response({"detail": str(error)}, status=503)

    return FileResponse(archive, as_attachment=True,
        filename=native_test_download_name(native_test, "variantlar", "zip"),
        content_type="application/zip")


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_questions_pdf_download_api(request, test_id):
    native_test = get_native_test_or_404(test_id)
    try:
        include_title = request.query_params.get("titulsiz") != "1"
        pdf_bytes = build_combined_questions_pdf_from_saved_variants(native_test, include_title=include_title)
    except ValueError as error:
        return Response({"detail": str(error)}, status=503)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(
        True, filename=native_test_download_name(native_test, "barcha savollar titulsiz" if not include_title else "barcha savollar titul bilan", "pdf")
    )
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_answer_sheets_pdf_download_api(request, test_id):
    native_test = get_native_test_or_404(test_id)
    from exams.services.word_native_zip_builder import cached_answer_sheets_pdf
    try:
        pdf_bytes = cached_answer_sheets_pdf(native_test)
    except ValueError as error:
        return Response({"detail": str(error)}, status=503)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(
        True, filename=native_test_download_name(native_test, "titul varaqlari", "pdf")
    )
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_variant_download_api(request, variant_id):
    variant = get_native_variant_or_404(variant_id)

    if not variant.docx_file:
        return Response(
            {"detail": "Variant fayli topilmadi."},
            status=status.HTTP_404_NOT_FOUND,
        )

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


def run_omr_in_parallel(scan_files, question_count, fill_threshold):
    """Har bir rasm uchun (natija, xato) juftligini kirish tartibida qaytaradi."""
    import os
    from concurrent.futures import ThreadPoolExecutor

    def work(item):
        _file_name, image_bytes = item
        try:
            return process_answer_sheet_image_bytes(
                image_bytes=image_bytes,
                question_count=question_count,
                fill_threshold=fill_threshold,
            ), None
        except Exception as error:  # xato shu fayl natijasiga yoziladi
            return None, error

    if len(scan_files) <= 1:
        return [work(item) for item in scan_files]

    configured = int(os.getenv("OMR_WORKERS", "0") or 0)
    workers = max(1, min(len(scan_files), configured or (os.cpu_count() or 2)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(work, scan_files))


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_check_api(request, test_id):
    native_test = get_native_test_or_404(test_id)
    from exams.services.word_answer_keys import test_key_ready, PENDING_MESSAGE
    if not test_key_ready(native_test):
        return Response({"detail": PENDING_MESSAGE}, status=400)

    # Telefondan bir nechta rasm birdaniga yuboriladi (scan_file takrorlanadi).
    uploaded_files = request.FILES.getlist("scan_file")

    try:
        fill_threshold = float(request.data.get("fill_threshold", 0.28))
    except Exception:
        fill_threshold = 0.28

    if not uploaded_files:
        return Response(
            {"detail": "Scan fayl yuklanmadi."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        scan_files = []
        for uploaded_file in uploaded_files:
            scan_files.extend(extract_scan_files(uploaded_file))

        # Rasmlarni parallel o'qiymiz — OpenCV ishlayotganda Python GIL bo'shaydi,
        # shuning uchun 30 ta varaq bir necha baravar tezroq tekshiriladi.
        omr_outcomes = run_omr_in_parallel(
            scan_files,
            question_count=native_test.question_count,
            fill_threshold=fill_threshold,
        )

        session = WordNativeScanSession.objects.create(
            native_test=native_test,
        )

        from exams.services.handwriting import temporary_name_crop
        previews = {}
        current_preview = ""

        def create_scan_result(**fields):
            result = WordNativeScanResult.objects.create(**fields)
            if current_preview:
                previews[result.pk] = current_preview
            return result

        for (file_name, _image_bytes), (omr_result, omr_error) in zip(scan_files, omr_outcomes):
            current_preview = temporary_name_crop(_image_bytes)
            try:
                name_fields = {}
                if omr_error is not None:
                    raise omr_error

                name_fields = omr_result.get("student_names") or {}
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

                    if sheet_result.get("quality_warning") or omr_result.get("quality_warning"):
                        # Telefon rasmida varaq aniqlanmadi — taxminiy baho qo'ymaymiz.
                        create_scan_result(
                            **name_fields,
                            session=session,
                            file_name=result_file_name,
                            detected_answers=detected_answers,
                            total_questions=native_test.question_count,
                            status="error",
                            error_message=omr_result.get("quality_warning") or sheet_result.get("quality_warning"),
                        )
                        continue

                    variant = None

                    # 1) Eng ishonchli yo'l: varaqdagi 3 xonali Variant blokidan topamiz.
                    if detected_variant_number is not None:
                        variant = native_test.variants.filter(
                            variant_number=detected_variant_number,
                        ).first()

                    # 2) Agar variant bloki o'qilmasa, 4 xonali ID orqali topamiz.
                    # O'quvchilar bazasi bilan yaratilgan variantlarda student_id_number bo'ladi.
                    if variant is None and detected_id_number is not None:
                        variant = native_test.variants.filter(
                            student_id_number=detected_id_number,
                        ).first()

                    # 3) Fallback: eski fayllarda ID=variant_number bo'lishi mumkin.
                    if variant is None and detected_id_number is not None:
                        variant = native_test.variants.filter(
                            variant_number=detected_id_number,
                        ).first()

                    # 4) Oxirgi fallback: fayl nomidan variant raqamini olish.
                    if variant is None and detected_variant_number is None:
                        guessed_variant_number = guess_variant_number_from_filename(
                            file_name=file_name,
                            native_test=native_test,
                        )

                        if guessed_variant_number is not None:
                            detected_variant_number = guessed_variant_number
                            variant = native_test.variants.filter(
                                variant_number=detected_variant_number,
                            ).first()

                    if variant is None:
                        create_scan_result(
                            **name_fields,
                            session=session,
                            file_name=result_file_name,
                            detected_variant_number=detected_variant_number,
                            detected_id_number=detected_id_number,
                            detected_answers=detected_answers,
                            total_questions=native_test.question_count,
                            status="error",
                            error_message=(
                                "Variant aniqlanmadi yoki bazada topilmadi. "
                                f"O'qilgan variant: {detected_variant_number or '-'}, "
                                f"o'qilgan ID: {str(detected_id_number).zfill(4) if detected_id_number is not None else '-'}"
                                + (f". {omr_result['quality_warning']}" if omr_result.get("quality_warning") else "")
                            ),
                        )
                        continue

                    if detected_variant_number is None:
                        detected_variant_number = variant.variant_number

                    # ID bo‘yicha faqat shu testdagi o‘quvchi ro‘yxatidan foydalanamiz.
                    if detected_id_number is not None:
                        student = native_test.variants.filter(
                            student_id_number=detected_id_number
                        ).exclude(student_full_name="").first()
                        if student:
                            parts = student.student_full_name.strip().split(maxsplit=1)
                            name_fields.update(
                                student_family_name=parts[0],
                                student_first_name=parts[1] if len(parts) > 1 else "",
                                student_name_needs_review=False,
                            )

                    comparison = compare_detected_answers_with_key(
                        detected_answers=detected_answers,
                        answer_key=variant.answer_key,
                    )

                    create_scan_result(
                            **name_fields,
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
                create_scan_result(
                            **name_fields,
                    session=session,
                    file_name=file_name,
                    total_questions=native_test.question_count,
                    status="error",
                    error_message=str(error),
                )

    except Exception as error:
        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = WordNativeScanSessionSerializer(
        session,
        context={"request": request},
    )

    payload = dict(serializer.data)
    payload["results"] = [
        {**row, "student_name_preview": previews.get(row["id"], "")}
        for row in payload["results"]
    ]
    response = Response(payload, status=status.HTTP_201_CREATED)
    response["Cache-Control"] = "no-store"
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_scan_session_api(request, session_id):
    session = get_scan_session_or_404(session_id)

    serializer = WordNativeScanSessionSerializer(
        session,
        context={"request": request},
    )

    return Response(serializer.data)


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_scan_docx_download_api(request, session_id):
    session = get_scan_session_or_404(session_id)

    docx_buffer = build_scan_results_docx(session)

    response = HttpResponse(
        docx_buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = (
        content_disposition_header(True, filename=scan_results_download_filename(session, "docx"))
    )

    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_scan_pdf_download_api(request, session_id):
    session = get_scan_session_or_404(session_id)
    docx_buffer = build_scan_results_docx(session)
    pdf_files, diagnostics = convert_docx_items_to_pdf_bytes([
        {"key": "scan-results", "docx_bytes": docx_buffer.getvalue()}
    ])
    pdf_bytes = pdf_files.get("scan-results")
    if not pdf_bytes:
        detail = "Natija PDF fayliga aylantirilmadi. Microsoft Word yoki LibreOffice o‘rnatilganini tekshiring."
        if diagnostics:
            detail += " " + diagnostics
        return Response({"detail": detail}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(True, filename=scan_results_download_filename(session, "pdf"))
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_least_worked_questions_docx_download_api(request, session_id):
    session = get_scan_session_or_404(session_id)
    try:
        docx_buffer = build_least_worked_questions_docx(session)
    except (OSError, ValueError) as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)

    response = HttpResponse(
        docx_buffer.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    response["Content-Disposition"] = content_disposition_header(
        True,
        filename=least_worked_questions_download_filename(session, "docx"),
    )
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_least_worked_questions_pdf_download_api(request, session_id):
    session = get_scan_session_or_404(session_id)
    try:
        docx_buffer = build_least_worked_questions_docx(session)
    except (OSError, ValueError) as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
    pdf_files, diagnostics = convert_docx_items_to_pdf_bytes([
        {"key": "least-worked-questions", "docx_bytes": docx_buffer.getvalue()}
    ])
    pdf_bytes = pdf_files.get("least-worked-questions")
    if not pdf_bytes:
        detail = "Savollar tahlili PDF fayliga aylantirilmadi. Microsoft Word yoki LibreOffice o‘rnatilganini tekshiring."
        if diagnostics:
            detail += " " + diagnostics
        return Response({"detail": detail}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = content_disposition_header(
        True,
        filename=least_worked_questions_download_filename(session, "pdf"),
    )
    return response


@api_view(["GET", "DELETE"])
@permission_classes([AllowAny])
def word_native_variant_detail_api(request, variant_id):
    variant = get_native_variant_or_404(variant_id)

    if request.method == "GET":
        serializer = WordNativeVariantSerializer(
            variant,
            context={"request": request},
        )

        return Response(serializer.data)

    if request.method == "DELETE":
        variant.delete()

        return Response(
            {"detail": "Variant o'chirildi."},
            status=status.HTTP_204_NO_CONTENT,
        )


# ============================================================
# WORD NATIVE ONLINE TEST API
# ============================================================

ONLINE_ANSWER_LABELS = ["A", "B", "C", "D"]


def _online_safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def _online_normalize_answer(value):
    if value is None:
        return ""

    text = str(value).strip().upper()
    text = text.replace(")", "").replace(".", "").strip()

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

    return mapping.get(text, "")


def _online_variant_title(native_test, variant):
    title = getattr(native_test, "title", "") or "Test"
    return f"{title} — Variant {variant.variant_number}"


def _online_clean_text(value):
    text = str(value or "")
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _online_has_content(content):
    if not isinstance(content, dict):
        return False

    text = _online_clean_text(content.get("text", ""))
    images = content.get("images", [])

    return bool(text or images)


def _online_cell_images(cell):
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

        images.append(
            {
                "data_url": f"data:{content_type};base64,{encoded}",
                "content_type": content_type,
            }
        )

    return images


def _online_cell_content(cell):
    if cell is None:
        return {
            "text": "",
            "images": [],
        }

    return {
        "text": _online_clean_text(getattr(cell, "text", "") or ""),
        "images": _online_cell_images(cell),
    }


def _online_content_from_raw(value, fallback_text=""):
    if isinstance(value, dict):
        text = _online_clean_text(value.get("text", "") or fallback_text)
        images = value.get("images", [])

        if not isinstance(images, list):
            images = []

        return {
            "text": text,
            "images": images,
        }

    return {
        "text": _online_clean_text(fallback_text),
        "images": [],
    }


def _online_extract_original_question_lookup(native_test):
    lookup = {}

    try:
        original_path = native_test.original_file.path
    except Exception:
        return lookup

    if not original_path:
        return lookup

    try:
        parsed_questions = parse_native_questions_from_docx(original_path)
    except Exception:
        return lookup

    if not isinstance(parsed_questions, list):
        return lookup

    for index, question in enumerate(parsed_questions, start=1):
        if not isinstance(question, dict):
            continue

        source_row = _online_safe_int(
            question.get("source_row")
            or question.get("row_number")
            or question.get("row")
            or index
        )

        if source_row:
            lookup[source_row] = question

    return lookup


def _online_content_from_original_question(original_question):
    if not isinstance(original_question, dict):
        return {
            "text": "",
            "images": [],
        }

    cell = (
        original_question.get("question_cell")
        or original_question.get("cell")
        or original_question.get("question")
    )

    content = _online_cell_content(cell)

    if _online_has_content(content):
        return content

    text = (
        original_question.get("question_text")
        or original_question.get("text")
        or ""
    )

    return {
        "text": _online_clean_text(text),
        "images": [],
    }


def _online_options_from_original_question(original_question):
    if not isinstance(original_question, dict):
        return []

    raw_options = (
        original_question.get("options")
        or original_question.get("answers")
        or []
    )

    if not isinstance(raw_options, list):
        return []

    options = []

    for index, item in enumerate(raw_options):
        if not isinstance(item, dict):
            continue

        fallback_label = (
            ONLINE_ANSWER_LABELS[index]
            if index < len(ONLINE_ANSWER_LABELS)
            else ""
        )

        label = _online_normalize_answer(
            item.get("new_label")
            or item.get("label")
            or item.get("original_label")
            or fallback_label
        )

        if not label:
            continue

        cell = (
            item.get("cell")
            or item.get("option_cell")
            or item.get("answer_cell")
        )

        content = _online_cell_content(cell)

        if not _online_has_content(content):
            content = _online_content_from_raw(
                item.get("content"),
                fallback_text=item.get("text") or label,
            )

        if not _online_has_content(content):
            content = {
                "text": label,
                "images": [],
            }

        options.append(
            {
                "label": label,
                "content": content,
            }
        )

    options.sort(
        key=lambda item: ONLINE_ANSWER_LABELS.index(item["label"])
        if item["label"] in ONLINE_ANSWER_LABELS
        else 99
    )

    return options


def _online_default_options():
    return [
        {
            "label": label,
            "content": {
                "text": label,
                "images": [],
            },
        }
        for label in ONLINE_ANSWER_LABELS
    ]


def _online_normalize_options(raw_options):
    options = []

    if isinstance(raw_options, list):
        for index, item in enumerate(raw_options):
            if not isinstance(item, dict):
                continue

            fallback_label = (
                ONLINE_ANSWER_LABELS[index]
                if index < len(ONLINE_ANSWER_LABELS)
                else ""
            )

            label = _online_normalize_answer(
                item.get("label")
                or item.get("new_label")
                or item.get("original_label")
                or fallback_label
            )

            if not label:
                continue

            content = item.get("content")

            if not isinstance(content, dict):
                content = {
                    "text": item.get("text", "") or label,
                    "images": item.get("images", []) or [],
                }

            option_content = _online_content_from_raw(
                content,
                fallback_text=label,
            )

            if not _online_has_content(option_content):
                option_content = {
                    "text": label,
                    "images": [],
                }

            options.append(
                {
                    "label": label,
                    "content": option_content,
                }
            )

    if not options:
        options = _online_default_options()

    options.sort(
        key=lambda item: ONLINE_ANSWER_LABELS.index(item["label"])
        if item["label"] in ONLINE_ANSWER_LABELS
        else 99
    )

    return options


def _online_question_from_answer_row(row, answer_key, original_lookup=None):
    if not isinstance(row, dict):
        row = {}

    question_number = _online_safe_int(row.get("question_number"))
    question_key = str(question_number)

    correct_answer = normalize_key(
        row.get("correct_answer")
        or answer_key.get(question_key)
    )

    source_row = _online_safe_int(row.get("source_row"))
    original_question = None

    if original_lookup and source_row:
        original_question = original_lookup.get(source_row)

    question_content = _online_content_from_raw(
        row.get("question_content"),
        fallback_text=row.get("question_text") or ""
    )

    if not _online_has_content(question_content) and original_question:
        question_content = _online_content_from_original_question(original_question)

    if not _online_has_content(question_content):
        question_content = {
            "text": f"{question_number}-savol",
            "images": [],
        }

    raw_options = row.get("options") or row.get("online_options") or []
    options = _online_normalize_options(raw_options)

    row_has_real_options = bool(raw_options)

    if (not row_has_real_options or not options) and original_question:
        original_options = _online_options_from_original_question(original_question)

        if original_options:
            options = original_options

    if not options:
        options = _online_default_options()

    return {
        "number": question_number,
        "source_row": source_row or row.get("source_row"),
        "content": question_content,
        "options": options,
        "correct_answer": correct_answer,
        "online_ready": bool(question_number and correct_answer and len(options) >= 2),
    }


def _online_questions_from_answer_rows(native_test, variant):
    answer_rows = variant.answer_rows or []
    answer_key = variant.answer_key or {}

    if not isinstance(answer_rows, list):
        answer_rows = []

    if not isinstance(answer_key, dict):
        answer_key = {}

    original_lookup = _online_extract_original_question_lookup(native_test)

    questions = []

    for row in answer_rows:
        if not isinstance(row, dict):
            continue

        question = _online_question_from_answer_row(
            row=row,
            answer_key=answer_key,
            original_lookup=original_lookup,
        )

        if question["number"]:
            questions.append(question)

    questions.sort(key=lambda item: item["number"])
    return questions


def _online_questions_from_answer_key(variant):
    answer_key = variant.answer_key or {}

    if not isinstance(answer_key, dict):
        answer_key = {}

    questions = []

    for key, value in answer_key.items():
        question_number = _online_safe_int(key)

        if not question_number:
            continue

        correct_answer = normalize_key(value)

        questions.append(
            {
                "number": question_number,
                "source_row": None,
                "content": {
                    "text": f"{question_number}-savol",
                    "images": [],
                },
                "options": _online_default_options(),
                "correct_answer": correct_answer,
                "online_ready": bool(correct_answer),
            }
        )

    questions.sort(key=lambda item: item["number"])
    return questions


def _online_build_questions(native_test, variant):
    questions = _online_questions_from_answer_rows(
        native_test=native_test,
        variant=variant,
    )

    if questions:
        return questions

    return _online_questions_from_answer_key(variant)


def _online_public_question(question):
    return {
        "number": question["number"],
        "source_row": question.get("source_row"),
        "content": question["content"],
        "options": question["options"],
        "online_ready": question.get("online_ready", False),
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_online_variants_api(request, test_id):
    native_test = get_native_test_or_404(test_id)
    variants = native_test.variants.all().order_by("variant_number")

    variant_items = []

    for variant in variants:
        questions = _online_build_questions(native_test, variant)
        ready_questions = sum(
            1
            for question in questions
            if question.get("online_ready")
        )
        total_questions = len(questions)

        variant_items.append(
            {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": _online_variant_title(native_test, variant),
                "question_count": total_questions,
                "ready_questions": ready_questions,
                "online_ready": bool(total_questions and ready_questions == total_questions),
            }
        )

    return Response(
        {
            "test": {
                "id": native_test.id,
                "title": native_test.title,
                "subject": getattr(native_test, "subject", "") or "",
                "question_count": native_test.question_count,
                "variant_count": native_test.variant_count,
            },
            "variants": variant_items,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_online_variant_api(request, test_id, variant_id):
    native_test = get_native_test_or_404(test_id)
    variant = get_object_or_404(
        WordNativeVariant,
        id=variant_id,
        native_test=native_test,
    )

    questions = _online_build_questions(native_test, variant)
    online_ready = bool(questions) and all(
        question.get("online_ready")
        for question in questions
    )

    return Response(
        {
            "test": {
                "id": native_test.id,
                "title": native_test.title,
                "subject": getattr(native_test, "subject", "") or "",
                "question_count": native_test.question_count,
            },
            "variant": {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": _online_variant_title(native_test, variant),
                "question_count": len(questions),
                "online_ready": online_ready,
            },
            "questions": [
                _online_public_question(question)
                for question in questions
            ],
            "message": (
                "Online savollar tayyor."
                if online_ready
                else "Bu variantda javob kaliti yetarli emas."
            ),
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def word_native_online_submit_api(request, test_id, variant_id):
    native_test = get_native_test_or_404(test_id)
    variant = get_object_or_404(
        WordNativeVariant,
        id=variant_id,
        native_test=native_test,
    )

    from exams.services.word_answer_keys import variant_key_ready, PENDING_MESSAGE
    if not variant_key_ready(variant):
        return Response({"detail": PENDING_MESSAGE}, status=400)
    questions = _online_build_questions(native_test, variant)

    if not questions:
        return Response(
            {
                "detail": "Bu variant bo'yicha savollar topilmadi.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    payload_answers = request.data.get("answers", {})

    if not isinstance(payload_answers, dict):
        return Response(
            {
                "detail": "answers object formatida yuborilishi kerak.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    total = len(questions)
    correct_count = 0
    wrong_count = 0
    blank_count = 0
    details = []

    for question in questions:
        number = question["number"]
        question_key = str(number)

        selected_answer = _online_normalize_answer(
            payload_answers.get(question_key)
        )
        correct_answer = normalize_key(
            question.get("correct_answer")
        )

        if is_full_credit(correct_answer):
            status_value = "correct"
            correct_count += 1
        elif not selected_answer:
            status_value = "blank"
            blank_count += 1
        elif selected_answer == correct_answer:
            status_value = "correct"
            correct_count += 1
        else:
            status_value = "wrong"
            wrong_count += 1

        details.append(
            {
                "number": number,
                "selected_answer": selected_answer,
                "correct_answer": correct_answer,
                "status": status_value,
                "content": question["content"],
                "options": question["options"],
            }
        )

    score_percent = round((correct_count / total) * 100, 2) if total else 0

    return Response(
        {
            "test": {
                "id": native_test.id,
                "title": native_test.title,
                "subject": getattr(native_test, "subject", "") or "",
            },
            "variant": {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": _online_variant_title(native_test, variant),
            },
            "summary": {
                "total_questions": total,
                "correct_count": correct_count,
                "wrong_count": wrong_count,
                "blank_count": blank_count,
                "score_percent": score_percent,
            },
            "details": details,
        }
    )


@api_view(["PATCH"])
@permission_classes([AllowAny])
def word_native_scan_name_api(request, result_id):
    result = get_object_or_404(WordNativeScanResult, pk=result_id)
    if "student_full_name" in request.data:
        full_name = request.data.get("student_full_name")
        if not isinstance(full_name, str) or not full_name.strip() or len(full_name.strip()) > 200:
            return Response({"detail": "F.I.Sh. 1–200 belgidan iborat bo‘lishi kerak."}, status=400)
        parts = full_name.strip().split(maxsplit=1)
        values = {
            "student_family_name": parts[0] if len(parts) > 1 else "",
            "student_first_name": parts[1] if len(parts) > 1 else parts[0],
        }
        if any(len(value) > 100 for value in values.values()):
            return Response({"detail": "F.I.Sh. qismlaridan biri juda uzun."}, status=400)
    else:
        values = {}
        for field in ("student_first_name", "student_family_name"):
            value = request.data.get(field)
            if not isinstance(value, str) or len(value.strip()) > 100:
                return Response({"detail": "Ism va familiya 100 belgidan oshmasligi kerak."}, status=400)
            values[field] = value.strip()
    fields = tuple(values)
    for field, value in values.items():
        setattr(result, field, value)
    result.student_name_needs_review = False
    result.save(update_fields=[*fields, "student_name_needs_review"])
    return Response(WordNativeScanResultSerializer(result).data)
