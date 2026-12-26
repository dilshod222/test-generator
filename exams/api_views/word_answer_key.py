from django.db import transaction
from django.shortcuts import get_object_or_404
from openpyxl import load_workbook
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from telegram_app.notify import notify_test
from exams.models import WordNativeTest, WordNativeScanResult
from exams.services.word_answer_keys import original_catalog, remap_rows, variant_key_ready
from exams.services.answer_policy import normalize_key, FULL_CREDIT
from exams.services.word_question_parser import parse_combined_variants

MAX_EXCEL_BYTES = 20 * 1024 * 1024


def _save_answer_keys(test, catalog, answers):
    for key, raw in answers.items():
        if not isinstance(raw, str) or (raw.strip() and not normalize_key(raw)):
            raise ValueError("Javob A, B, C, D, To‘g‘ri javob yo‘q yoki bo‘sh bo‘lishi mumkin.")
        catalog[key]["answer"] = normalize_key(raw)

    variants = list(test.variants.select_for_update())
    for variant in variants:
        variant.answer_rows, variant.answer_key = remap_rows(variant.answer_rows, catalog)
        if not variant_key_ready(variant) and variant.scan_results.filter(status="ok").exists():
            raise ValueError("Tekshirilgan variantning kalitini bo‘shatib bo‘lmaydi. To‘g‘ri javobni tanlang.")
        variant.save(update_fields=["answer_rows", "answer_key"])
        from exams.web_views.word_native import compare_detected_answers_with_key
        for result in WordNativeScanResult.objects.select_for_update().filter(variant=variant, status="ok"):
            effective_answers = dict(result.detected_answers or {})
            effective_answers.update(result.manual_answer_corrections or {})
            scores = compare_detected_answers_with_key(effective_answers, variant.answer_key)
            for field, value in scores.items():
                setattr(result, field, value)
            result.save(update_fields=list(scores))
    test.source_questions = catalog
    test.save(update_fields=["source_questions", "updated_at"])
    notify_test(test, created=False)


def _read_answer_excel(upload, catalog):
    if not upload.name.lower().endswith(".xlsx"):
        raise ValueError("Javoblar fayli .xlsx formatida bo‘lishi kerak.")
    if upload.size > MAX_EXCEL_BYTES:
        raise ValueError("Excel fayli 20 MB dan katta.")
    try:
        upload.seek(0)
        workbook = load_workbook(upload, read_only=True, data_only=True)
    except Exception as error:
        raise ValueError("Excel faylini ochib bo‘lmadi. Fayl buzilmaganini tekshiring.") from error

    sheet = workbook.active
    errors = []
    def clean_header(value):
        return " ".join(str(value or "").strip().lower().split())
    has_headers = (
        clean_header(sheet.cell(1, 1).value) == "savol raqami"
        and clean_header(sheet.cell(1, 2).value) == "javoblar"
    )
    # Ayrim tayyor javob jadvallari sarlavhasiz, 1-qatorning o‘zidan
    # savol raqami va javob bilan boshlanadi.
    first_number = sheet.cell(1, 1).value
    first_answer = str(sheet.cell(1, 2).value or "").strip().upper()
    try:
        first_number_value = float(str(first_number).strip())
        starts_with_answers = first_number_value.is_integer() and first_number_value >= 1
    except (TypeError, ValueError):
        starts_with_answers = False
    starts_with_answers = starts_with_answers and (
        first_answer in {"", "-", "A", "B", "C", "D", "*", "ALL", "TO‘G‘RI JAVOB YO‘Q", "TO'G'RI JAVOB YO'Q", "HAMMAGA 1 BALL"}
    )
    if not has_headers and not starts_with_answers:
        if clean_header(sheet.cell(1, 1).value) != "savol raqami":
            errors.append("1-qator, A ustun: sarlavha ‘Savol raqami’ bo‘lishi yoki jadval savol raqamidan boshlanishi kerak.")
        if clean_header(sheet.cell(1, 2).value) != "javoblar":
            errors.append("1-qator, B ustun: sarlavha ‘Javoblar’ bo‘lishi kerak.")
        workbook.close()
        raise ValueError("Excel jadvalining boshlanishi noto‘g‘ri. " + " ".join(errors))

    ordered_keys = list(catalog)
    by_question_number = {}
    for key, item in catalog.items():
        raw_number = str(item.get("number", "")).strip()
        try:
            number_value = float(raw_number)
            number = str(int(number_value)) if number_value.is_integer() else raw_number
        except ValueError:
            number = raw_number
        if number in by_question_number:
            by_question_number[number] = None
        else:
            by_question_number[number] = key
    unique_original_numbers = bool(by_question_number) and all(by_question_number.values())
    if unique_original_numbers:
        unique_original_numbers = all(number.isdigit() and int(number) > 0 for number in by_question_number)
    if unique_original_numbers:
        expected_numbers = list(by_question_number)
    else:
        expected_numbers = [str(number) for number in range(1, len(ordered_keys) + 1)]
        by_question_number = {number: key for number, key in zip(expected_numbers, ordered_keys)}

    answers_by_key = {}
    row_for_number = {}
    first_data_row = 2 if has_headers else 1
    for row_number in range(first_data_row, sheet.max_row + 1):
        raw_number = sheet.cell(row_number, 1).value
        raw_answer = sheet.cell(row_number, 2).value
        if raw_number is None and (raw_answer is None or str(raw_answer).strip() == ""):
            continue
        try:
            numeric = float(str(raw_number).strip())
            if not numeric.is_integer() or numeric < 1:
                raise ValueError
            question_number = str(int(numeric))
        except (TypeError, ValueError):
            errors.append(f"{row_number}-qator: savol raqami musbat butun son bo‘lishi kerak.")
            continue
        if question_number in row_for_number:
            errors.append(f"{row_number}-qator: {question_number}-savol raqami takrorlangan (oldingi qator: {row_for_number[question_number]}).")
            continue
        row_for_number[question_number] = row_number

        key = by_question_number.get(question_number)
        if key is None:
            errors.append(f"{row_number}-qator: {question_number}-savol testda topilmadi yoki raqam takrorlangan.")
            continue

        answer_text = str(raw_answer or "").strip().upper()
        if answer_text in {"", "-"}:
            answer = ""
        elif answer_text in {"*", "ALL", "TO‘G‘RI JAVOB YO‘Q", "TO'G'RI JAVOB YO'Q", "HAMMAGA 1 BALL"}:
            answer = FULL_CREDIT
        else:
            answer = normalize_key(answer_text)
            if answer not in {"A", "B", "C", "D"}:
                errors.append(f"{row_number}-qator ({question_number}-savol): javob A, B, C, D, ‘*’ yoki bo‘sh bo‘lishi kerak.")
                continue
        answers_by_key[key] = answer

    missing = [number for number in expected_numbers if number not in row_for_number]
    if missing:
        errors.append("Jadvalda savol raqamlari yetishmaydi: " + ", ".join(map(str, missing)) + ". Har bir savol raqami bir marta bo‘lishi kerak.")
    workbook.close()
    if errors:
        raise ValueError("Excel faylida xatolar topildi:\n" + "\n".join(errors))
    return answers_by_key


def link_older_restored_test(test):
    """Upgrade an already-restored test so one variant's key can serve all variants."""
    existing = test.source_questions or {}
    if not existing or not any(str(key).startswith("restored-v") for key in existing):
        return
    if len(existing) <= test.question_count:
        return
    if not test.original_file or not test.original_file.path:
        raise ValueError("Umumiy Word fayli topilmadi. Testni umumiy Word faylidan qayta tiklang.")

    title, groups = parse_combined_variants(test.original_file.path)
    groups_by_number = {int(group["variant_number"]): group for group in groups}
    variants = list(test.variants.select_for_update().order_by("variant_number"))
    catalog = {}
    for variant in variants:
        group = groups_by_number.get(int(variant.variant_number))
        if group is None or len(group["questions"]) != len(variant.answer_rows or []):
            raise ValueError("Tiklangan testning savollarini umumiy Word bilan moslab bo‘lmadi. Testni qayta tiklang.")
        rows = sorted(variant.answer_rows or [], key=lambda row: int(row.get("question_number") or 0))
        for question, row in zip(group["questions"], rows):
            parsed_options = question["options"]
            row_options = sorted(row.get("options") or [], key=lambda option: option.get("label", ""))
            if len(row_options) != 4 or len(parsed_options) != 4:
                raise ValueError("Variantlardan birida A–D javoblar to‘liq topilmadi.")
            old_correct = normalize_key(row.get("correct_answer"))
            canonical_by_display = {}
            for parsed_option, saved_option in zip(parsed_options, row_options):
                canonical = parsed_option["original_label"]
                canonical_by_display[saved_option.get("label")] = canonical
                saved_option["original_label"] = canonical

            if old_correct in {"A", "B", "C", "D"}:
                old_correct = canonical_by_display.get(old_correct, "")
            row["correct_answer"] = old_correct
            row["source_id"] = question["source_id"]
            row["source_number"] = question["source_number"]
            row["source_file"] = question["source_file"]
            source_id = question["source_id"]
            entry = catalog.setdefault(source_id, {
                "number": question["source_number"],
                "file": question["source_file"],
                "text": question["question_cell"].text[:600],
                "answer": "",
            })
            if old_correct:
                if entry["answer"] and entry["answer"] != old_correct:
                    raise ValueError("Oldingi variantlarda bu savolning javob kalitlari mos kelmadi. Original Word faylni qayta yuklang.")
                entry["answer"] = old_correct
        variant.answer_rows, _ = remap_rows(rows, catalog)
        variant.answer_key = {str(row["question_number"]): row["correct_answer"] for row in variant.answer_rows}
        variant.save(update_fields=["answer_rows", "answer_key"])

    test.source_questions = catalog
    test.save(update_fields=["source_questions", "updated_at"])


def payload(test, catalog, selected_variant_id=None):
    restored = any(str(item.get("file", "")).startswith("Variant ") for item in catalog.values())
    variants = []
    if restored:
        for variant in test.variants.all().order_by("variant_number"):
            rows = []
            if str(variant.id) == str(selected_variant_id):
                for row in variant.answer_rows or []:
                    rows.append({
                        "question_number": row.get("question_number"),
                        "source_id": str(row.get("source_id", "")),
                        "question_content": row.get("question_content") or {},
                        "options": row.get("options") or [],
                    })
            variants.append({
                "id": variant.id,
                "number": variant.variant_number,
                "id_number": variant.student_id_number,
                "student_full_name": variant.student_full_name,
                "questions": rows,
            })
    return {"title": test.title,
            "questions": [{"id": key, **item} for key, item in catalog.items()],
            "restored_variants": restored,
            "variants": variants,
            "ready": all(variant_key_ready(v) for v in test.variants.all()) and test.variants.exists(),
            "saved_count": sum(bool(item["answer"]) for item in catalog.values()),
            "revision": test.updated_at.isoformat()}


@api_view(["GET", "PUT"])
@permission_classes([AllowAny])
def word_native_answer_key_api(request, test_id):
    # Same local/offline access policy as the existing native-test APIs.
    try:
        with transaction.atomic():
            test = get_object_or_404(WordNativeTest.objects.select_for_update(), pk=test_id)
            link_older_restored_test(test)
            catalog = original_catalog(test)
            if request.method == "GET":
                return Response(payload(test, catalog, request.query_params.get("variant_id")))
            if request.data.get("revision") != test.updated_at.isoformat():
                return Response({"detail": "Test boshqa oynada o'zgargan. Sahifani yangilang va qayta kiriting."}, status=409)
            answers = request.data.get("answers")
            if not isinstance(answers, dict) or set(answers) - set(catalog):
                raise ValueError("Javoblar yoki original savol raqamlari noto'g'ri.")
            restored = any(str(item.get("file", "")).startswith("Variant ") for item in catalog.values())
            selected_variant = None
            selected_rows = {}
            if restored:
                variant_id = request.data.get("variant_id")
                if not variant_id:
                    raise ValueError("Javob kiritish uchun variantni tanlang.")
                selected_variant = test.variants.filter(pk=variant_id).first()
                if selected_variant is None:
                    raise ValueError("Tanlangan variant ushbu testga tegishli emas.")
                selected_rows = {
                    str(row.get("source_id", "")): row
                    for row in selected_variant.answer_rows or []
                }
            normalized_answers = {}
            for key, raw in answers.items():
                if not isinstance(raw, str) or (raw.strip() and not normalize_key(raw)):
                    raise ValueError("Javob A, B, C, D, To‘g‘ri javob yo‘q yoki bo‘sh bo‘lishi mumkin.")
                normalized = normalize_key(raw)
                if restored and normalized and normalized != "ALL":
                    row = selected_rows.get(key)
                    if row is None:
                        raise ValueError("Tanlangan variantda mos savol topilmadi.")
                    option = next((item for item in row.get("options", []) if item.get("label") == normalized), None)
                    if option is None:
                        raise ValueError("Tanlangan variantda shu javob harfi topilmadi.")
                    normalized = normalize_key(option.get("original_label"))
                    if not normalized:
                        raise ValueError("Variantlardagi javoblarni moslab bo‘lmadi.")
                normalized_answers[key] = normalized
            _save_answer_keys(test, catalog, normalized_answers)
            return Response(payload(test, catalog, request.data.get("variant_id")))
    except ValueError as error:
        return Response({"detail": str(error)}, status=400)


@api_view(["POST"])
@permission_classes([AllowAny])
def word_native_answer_excel_upload_api(request, test_id):
    upload = request.FILES.get("excel_file")
    if not upload:
        return Response({"detail": "Javoblar Excel faylini tanlang."}, status=400)
    try:
        with transaction.atomic():
            test = get_object_or_404(WordNativeTest.objects.select_for_update(), pk=test_id)
            link_older_restored_test(test)
            catalog = original_catalog(test)
            if any(str(item.get("file", "")).startswith("Variant ") for item in catalog.values()):
                raise ValueError("Avval tiklangan testga original Word faylini yuklang, keyin Excel javoblar faylini kiriting.")
            revision = request.data.get("revision")
            if revision and revision != test.updated_at.isoformat():
                return Response({"detail": "Test boshqa oynada o‘zgargan. Sahifani yangilang va Excel faylni qayta yuklang."}, status=409)
            answers = _read_answer_excel(upload, catalog)
            _save_answer_keys(test, catalog, answers)
            return Response(payload(test, catalog))
    except ValueError as error:
        return Response({"detail": str(error)}, status=400)
