import re

from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from exams.models import (
    WordNativeTest,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)

from exams.word_native_views import (
    parse_native_questions_from_docx,
    save_variants_for_native_test,
    build_zip_from_saved_variants,
    extract_scan_files,
    compare_detected_answers_with_key,
    build_scan_results_docx,
)

from exams.word_native_omr import process_answer_sheet_image_bytes

from .serializers import (
    WordNativeTestSerializer,
    WordNativeVariantSerializer,
    WordNativeScanSessionSerializer,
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


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([AllowAny])
def word_native_test_detail_api(request, test_id):
    native_test = get_native_test_or_404(test_id)

    if request.method == "GET":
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

        if title is not None:
            native_test.title = str(title).strip()

        if subject is not None:
            native_test.subject = str(subject).strip()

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

    if not word_file.name.lower().endswith(".docx"):
        return Response(
            {"detail": "Faqat .docx formatdagi Word fayl yuklang."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    create_kwargs = {
        "title": title,
        "subject": subject,
        "original_file": word_file,
        "variant_count": variant_count,
        "shuffle_questions": shuffle_questions,
        "shuffle_options": shuffle_options,
        "include_answer_sheet": include_answer_sheet,
    }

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

    zip_buffer = build_zip_from_saved_variants(native_test)

    response = HttpResponse(
        zip_buffer.getvalue(),
        content_type="application/zip",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="test_{native_test.id}_variants.zip"'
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

    response = HttpResponse(
        file_content,
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    response["Content-Disposition"] = (
        f'attachment; filename="variant_{variant.variant_number}.docx"'
    )

    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_check_api(request, test_id):
    native_test = get_native_test_or_404(test_id)

    uploaded_file = request.FILES.get("scan_file")

    try:
        fill_threshold = float(request.data.get("fill_threshold", 0.28))
    except Exception:
        fill_threshold = 0.28

    if not uploaded_file:
        return Response(
            {"detail": "Scan fayl yuklanmadi."},
            status=status.HTTP_400_BAD_REQUEST,
        )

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

                detected_variant_number = omr_result.get("variant_number")
                detected_answers = omr_result.get("detected_answers", {})

                if detected_variant_number is None:
                    detected_variant_number = guess_variant_number_from_filename(
                        file_name=file_name,
                        native_test=native_test,
                    )

                if detected_variant_number is None:
                    WordNativeScanResult.objects.create(
                        session=session,
                        file_name=file_name,
                        detected_answers=detected_answers,
                        total_questions=native_test.question_count,
                        status="error",
                        error_message=(
                            "Variant raqami aniqlanmadi. "
                            "Fayl nomini variant raqamiga moslang: "
                            "masalan 1.png, 2.png yoki variant_1.png."
                        ),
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

    except Exception as error:
        return Response(
            {"detail": str(error)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    serializer = WordNativeScanSessionSerializer(
        session,
        context={"request": request},
    )

    return Response(
        serializer.data,
        status=status.HTTP_201_CREATED,
    )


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
        f'attachment; filename="scan_results_{session.id}.docx"'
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


from django.shortcuts import render

# Create your views here.
