from __future__ import annotations

import os
import re

from django.core.files.base import ContentFile
from django.db import transaction
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from api.serializers import WordNativeScanResultSerializer, WordNativeTestSerializer
from telegram_app.notify import notify_test
from exams.models import WordNativeScanResult, WordNativeTest, WordNativeVariant
from exams.services.download_names import native_test_download_name
from exams.services.test_backup import EXTENSION, build_backup, is_backup, restore_backup
from exams.services.monitoring import resolve_monitoring
from exams.services.word_answer_keys import prepare_questions
from exams.web_views.word_native import build_variant_docx, compare_detected_answers_with_key
from exams.services.word_question_parser import link_question_groups, parse_combined_variants, parse_questions, _cell_match_fingerprint
from exams.services.word_answer_keys import original_catalog, remap_rows
from exams.services.answer_policy import normalize_key
from exams.api_views.word_answer_key import link_older_restored_test

MAX_WORD_BYTES = 200 * 1024 * 1024


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_answer_source_upload_api(request, test_id):
    """Attach the source Word question order to a test restored from combined variants."""
    upload = request.FILES.get("word_file")
    if not upload:
        return Response({"detail": "Asl savollar Word faylini tanlang."}, status=status.HTTP_400_BAD_REQUEST)
    if not upload.name.lower().endswith(".docx"):
        return Response({"detail": "Asl test faqat .docx formatda bo‘lishi kerak."}, status=status.HTTP_400_BAD_REQUEST)
    if upload.size > MAX_WORD_BYTES:
        return Response({"detail": "Word fayl 200 MB dan katta."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)

    try:
        with transaction.atomic():
            test = get_object_or_404(WordNativeTest.objects.select_for_update(), pk=test_id)
            link_older_restored_test(test)
            current_catalog = original_catalog(test)
            if not any(str(item.get("file", "")).startswith("Variant ") for item in current_catalog.values()):
                raise ValueError("Bu test uchun asl Word fayli allaqachon tanlangan yoki bu tiklangan test emas.")

            upload.seek(0)
            source_questions = parse_questions(upload)
            if len(source_questions) != test.question_count:
                raise ValueError(f"Asl Word faylida {len(source_questions)} ta savol topildi, testda esa {test.question_count} ta savol bor.")
            _, groups = parse_combined_variants(test.original_file.path)
            linked_groups = [source_questions] + [group["questions"] for group in groups]

            old_label_maps = {}
            for group in groups[:1]:
                for question in group["questions"]:
                    option_hashes = [_cell_match_fingerprint(option["cell"]) for option in question["options"]]
                    old_labels = [option["original_label"] for option in question["options"]]
                    old_label_maps[question["source_id"]] = dict(zip(old_labels, option_hashes))

            link_question_groups(linked_groups)
            source_by_id = {question["source_id"]: question for question in source_questions}
            source_label_by_fingerprint = {}
            for question in source_questions:
                source_label_by_fingerprint[question["source_id"]] = {
                    _cell_match_fingerprint(option["cell"]): option["original_label"]
                    for option in question["options"]
                }

            old_to_source = {}
            for source_id, old_map in old_label_maps.items():
                by_fingerprint = source_label_by_fingerprint.get(source_id, {})
                old_to_source[source_id] = {label: by_fingerprint.get(fingerprint, "")
                                            for label, fingerprint in old_map.items()}

            source_catalog = {}
            for source_id, question in source_by_id.items():
                previous_answer = normalize_key(current_catalog.get(source_id, {}).get("answer"))
                if previous_answer in {"A", "B", "C", "D"}:
                    previous_answer = old_to_source.get(source_id, {}).get(previous_answer, "")
                    if not previous_answer:
                        raise ValueError("Oldingi javob kalitini original Worddagi variant bilan moslab bo‘lmadi.")
                parsed_answer = normalize_key(question.get("correct_original_label"))
                answer = parsed_answer or previous_answer
                source_catalog[source_id] = {
                    "number": question["source_number"],
                    "file": "",
                    "text": question["question_cell"].text[:600],
                    "answer": answer,
                }

            variants_by_number = {int(group["variant_number"]): group for group in groups}
            for variant in test.variants.select_for_update().order_by("variant_number"):
                group = variants_by_number.get(int(variant.variant_number))
                if group is None:
                    raise ValueError(f"{variant.variant_number}-variant umumiy Word faylida topilmadi.")
                parsed_by_number = {str(question["source_number"]): question for question in group["questions"]}
                rows = list(variant.answer_rows or [])
                for row in rows:
                    question = parsed_by_number.get(str(row.get("question_number")))
                    if question is None:
                        raise ValueError(f"{variant.variant_number}-variantdagi savollarni asl Word bilan moslab bo‘lmadi.")
                    options_by_display = {option.get("label"): option for option in row.get("options", [])}
                    old_correct = normalize_key(row.get("correct_answer"))
                    if old_correct in {"A", "B", "C", "D"}:
                        old_option = options_by_display.get(old_correct)
                        old_correct = old_to_source.get(question["source_id"], {}).get(
                            old_option.get("original_label") if old_option else "", ""
                        )
                        if not old_correct:
                            raise ValueError("Saqlangan javobni original Worddagi variant bilan moslab bo‘lmadi.")
                    row["correct_answer"] = old_correct
                    row["source_id"] = question["source_id"]
                    row["source_number"] = source_catalog[question["source_id"]]["number"]
                    row["source_file"] = ""
                    question_options = {
                        chr(ord("A") + index): option
                        for index, option in enumerate(question["options"])
                    }
                    for option in row.get("options", []):
                        parsed_option = question_options.get(option.get("label"))
                        if parsed_option is None:
                            raise ValueError("Asl Worddagi javob variantlarini moslab bo‘lmadi.")
                        option["original_label"] = parsed_option["original_label"]

                variant.answer_rows, variant.answer_key = remap_rows(rows, source_catalog)
                variant.save(update_fields=["answer_rows", "answer_key"])
                for result in WordNativeScanResult.objects.select_for_update().filter(variant=variant, status="ok"):
                    effective = dict(result.detected_answers or {})
                    effective.update(result.manual_answer_corrections or {})
                    scores = compare_detected_answers_with_key(effective, variant.answer_key)
                    for field, value in scores.items():
                        setattr(result, field, value)
                    result.save(update_fields=list(scores))

            test.source_questions = source_catalog
            test.save(update_fields=["source_questions", "updated_at"])
            notify_test(test, created=False)
            return Response(WordNativeTestSerializer(test, context={"request": request}).data)
    except Exception as error:
        return Response({"detail": str(error) or "Asl Word faylini test bilan moslab bo‘lmadi."}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_backup_download_api(request, test_id):
    """Testni xuddi shu variant va kalitlar bilan qayta ochadigan bitta fayl."""
    test = get_object_or_404(WordNativeTest, pk=test_id)
    try:
        content = build_backup(test)
    except (OSError, ValueError, KeyError):
        return Response({"detail": "Tiklash fayli tayyor bo‘lmadi: testning ba’zi fayllari topilmadi."}, status=503)
    response = HttpResponse(content, content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(
        True, native_test_download_name(test, "tiklash fayli", EXTENSION))
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def word_native_restore_combined_word_api(request):
    """Testni tiklash: .testgen fayldan to'liq, umumiy Word fayldan esa kalitsiz."""
    upload = request.FILES.get("word_file")
    if not upload:
        return Response({"detail": "Tiklash uchun faylni tanlang."}, status=status.HTTP_400_BAD_REQUEST)
    if upload.size > MAX_WORD_BYTES:
        return Response({"detail": "Fayl 200 MB dan katta."}, status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if is_backup(upload):
        try:
            test = restore_backup(upload)
        except Exception as error:
            return Response({"detail": f"Test tiklanmadi: {error}"}, status=status.HTTP_400_BAD_REQUEST)
        return Response(WordNativeTestSerializer(test, context={"request": request}).data, status=status.HTTP_201_CREATED)
    if not upload.name.lower().endswith(".docx"):
        return Response({"detail": "Testni tiklash uchun .testgen tiklash faylini yoki umumiy Word (.docx) faylni yuklang."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        upload.seek(0)
        if not upload.read(2) == b"PK":
            raise ValueError("Yuklangan fayl haqiqiy DOCX emas.")
        upload.seek(0)
        title, groups = parse_combined_variants(upload)
        if len(groups) > 1000:
            raise ValueError("Word faylida 1000 dan ortiq variant bor.")
    except Exception as error:
        return Response({"detail": str(error) or "Umumiy Word faylni o‘qib bo‘lmadi."}, status=status.HTTP_400_BAD_REQUEST)

    title = title[:255] or "Tiklangan test"
    valid_subjects = {value for value, _label in WordNativeTest.SUBJECT_CHOICES}
    subject = str(request.data.get("subject") or "other")
    if subject not in valid_subjects:
        subject = "other"

    created_files = []
    native_test = None
    try:
        with transaction.atomic():
            kwargs = {
                "title": title,
                "subject": subject,
                "variant_count": len(groups),
                "question_count": len(groups[0]["questions"]),
                "shuffle_questions": False,
                "shuffle_options": False,
                "include_answer_sheet": False,
            }
            try:
                monitoring = resolve_monitoring(request.data.get("monitoring_id"))
            except ValueError as error:
                raise ValueError(str(error))
            if monitoring is not None:
                kwargs["monitoring"] = monitoring
            native_test = WordNativeTest.objects.create(**kwargs)

            upload.seek(0)
            original = native_test.original_file
            original.save(os.path.basename(upload.name), ContentFile(upload.read()), save=False)
            created_files.append((original.storage, original.name))
            native_test.save(update_fields=["original_file"])

            catalog_questions = {}
            for group in groups:
                variant_number = int(group["variant_number"])
                id_number = group.get("student_id_number") or variant_number
                student_name = str(group.get("student_full_name") or "")[:255]
                questions = group["questions"]
                for question in questions:
                    catalog_questions.setdefault(question["source_id"], question)
                docx_buffer, answer_rows = build_variant_docx(
                    title=title,
                    variant_number=variant_number,
                    questions=questions,
                    shuffle_questions=False,
                    shuffle_options=False,
                    include_answer_sheet=False,
                    id_number=id_number,
                    student_full_name=student_name,
                )
                answer_key = {str(row["question_number"]): "" for row in answer_rows}
                variant = WordNativeVariant(
                    native_test=native_test,
                    variant_number=variant_number,
                    student_id_number=id_number,
                    student_full_name=student_name,
                    answer_key=answer_key,
                    answer_rows=answer_rows,
                )
                variant.docx_file.save(
                    f"restored_variant_{variant_number:04d}.docx",
                    ContentFile(docx_buffer.getvalue()),
                    save=False,
                )
                created_files.append((variant.docx_file.storage, variant.docx_file.name))
                variant.save()

            prepare_questions(native_test, list(catalog_questions.values()))

        notify_test(native_test, created=True)
        return Response(WordNativeTestSerializer(native_test, context={"request": request}).data, status=status.HTTP_201_CREATED)
    except Exception as error:
        if native_test is not None:
            native_test.delete()
        for storage, name in created_files:
            storage.delete(name)
        return Response({"detail": f"Test tiklanmadi: {error}"}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["PATCH"])
@permission_classes([AllowAny])
def word_native_scan_answer_correction_api(request, result_id, question_number):
    try:
        answer = str(request.data.get("answer", "")).strip().upper()
        if answer not in {"A", "B", "C", "D", "BLANK", "MULTIPLE", "AUTO"}:
            raise ValueError("Javob A, B, C, D, bo‘sh, bir nechta yoki skan javobi bo‘lishi kerak.")
        with transaction.atomic():
            result = get_object_or_404(
                WordNativeScanResult.objects.select_for_update().select_related("variant"),
                pk=result_id,
            )
            if result.status != "ok" or result.variant is None:
                raise ValueError("Faqat varianti aniqlangan tekshiruv natijasini tahrirlash mumkin.")
            if question_number < 1 or question_number > result.total_questions:
                raise ValueError("Savol raqami natijadagi savollar sonidan tashqarida.")
            corrections = dict(result.manual_answer_corrections or {})
            key = str(question_number)
            if answer == "AUTO":
                corrections.pop(key, None)
            else:
                corrections[key] = answer
            effective = dict(result.detected_answers or {})
            effective.update(corrections)
            scores = compare_detected_answers_with_key(effective, result.variant.answer_key)
            result.manual_answer_corrections = corrections
            for field, value in scores.items():
                setattr(result, field, value)
            result.save(update_fields=["manual_answer_corrections", *scores.keys()])
        return Response(WordNativeScanResultSerializer(result, context={"request": request}).data)
    except ValueError as error:
        return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
