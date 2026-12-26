import json
import os
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import MiniTest
from .service import authenticated_user, bot_call

LABELS = "ABCD"


def mini_scan_files(uploads):
    """Read image uploads and archives without extracting files to disk."""
    from exams.web_views.word_native import is_supported_scan_image
    from exams.services.scan_archives import extract_rar_scan_files

    scans = []
    total = 0
    for upload in uploads:
        if upload.size > 100 * 1024 * 1024:
            raise ValueError('Fayl hajmi 100 MB dan oshmasin.')
        name = Path(upload.name).name
        data = upload.read()
        suffix = Path(name).suffix.lower()
        if suffix == '.zip':
            try:
                with zipfile.ZipFile(BytesIO(data)) as archive:
                    entries = [i for i in archive.infolist() if not i.is_dir() and is_supported_scan_image(i.filename)]
                    if len(entries) + len(scans) > 100 or sum(i.file_size for i in entries) + total > 150 * 1024 * 1024:
                        raise ValueError('Rasmlar soni yoki hajmi chegaradan oshdi.')
                    items = [(Path(i.filename.replace('\\\\', '/')).name, archive.read(i)) for i in entries]
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
                raise ValueError('ZIP arxivini ochib bo‘lmadi.') from None
        elif suffix == '.rar':
            items = extract_rar_scan_files(data, is_supported_scan_image)
        elif is_supported_scan_image(name):
            items = [(name, data)]
        else:
            raise ValueError('JPG, PNG, WebP, ZIP yoki RAR yuklang.')
        scans.extend(items)
        total += sum(len(content) for _, content in items)
        if len(scans) > 100 or total > 150 * 1024 * 1024:
            raise ValueError('Rasmlar soni yoki hajmi chegaradan oshdi.')
    if not scans:
        raise ValueError('Rasm topilmadi.')
    return scans


def error(message, status=400):
    return JsonResponse({"error": str(message)}, status=status)


def user_id(request):
    return authenticated_user(request.POST.get("init_data", "") or
                              request.headers.get("X-Telegram-Init-Data", ""))


@require_GET
def app(request):
    return render(request, "telegram_app/app.html")


@csrf_exempt
@require_POST
def webhook(request):
    import hmac
    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    if not secret or not hmac.compare_digest(secret, request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")):
        return error("Ruxsat yo‘q.", 403)
    try:
        update = json.loads(request.body)
        from .chat import handle
        handle(update)
    except (ValueError, TypeError):
        return error("Telegram so‘rovi bajarilmadi.", 503)
    return JsonResponse({"ok": True})


def parse_upload(request):
    from exams.web_views.word_native import parse_native_questions_from_docx
    upload = request.FILES.get("file")
    if not upload or upload.size > 12 * 1024 * 1024:
        raise ValueError("12 MB gacha Word yoki PDF fayl tanlang.")
    suffix = Path(upload.name).suffix.lower()
    if suffix not in (".docx", ".pdf"):
        raise ValueError("DOCX yoki matnli PDF fayl yuklang.")
    with tempfile.TemporaryDirectory(prefix="mini-test-") as directory:
        path = Path(directory) / ("source" + suffix)
        with path.open("wb") as target:
            for chunk in upload.chunks():
                target.write(chunk)
        questions = parse_native_questions_from_docx(path)
        # DOCX kataklari fayl yopilgach ham xotirada qoladi.
    if not questions:
        raise ValueError("Savollar topilmadi.")
    return questions


@csrf_exempt
@require_POST
def preview(request):
    try:
        user_id(request)
    except (ValueError, TypeError, KeyError):
        return error("Telegram orqali ruxsat berilmagan.", 403)
    try:
        questions = parse_upload(request)
        return JsonResponse({"questions": [{"number": str(q.get("source_number", q["source_row"] - 1)),
            "answer": q.get("correct_original_label", "")} for q in questions]})
    except (ValueError, OSError) as exc:
        return error(exc)


@csrf_exempt
@require_POST
def generate(request):
    try:
        owner = user_id(request)
    except (ValueError, TypeError, KeyError):
        return error("Telegram orqali ruxsat berilmagan.", 403)
    try:
        title = request.POST.get("title", "").strip()[:160]
        count = int(request.POST.get("variants", "1"))
        size = int(request.POST.get("count", "0"))
        if not title or not 1 <= count <= 10 or not 0 <= size <= 60:
            raise ValueError("Nom va 1–10 variant kiriting. Savollar soni 0–60 bo‘lsin.")
        questions = parse_upload(request)
        if size == 0:
            size = len(questions)
        if size > len(questions) or size > 60:
            raise ValueError(f"Faylda {len(questions)} ta savol bor. Kerakli sonni kiriting, eng ko‘pi 60 ta.")
        answers = json.loads(request.POST.get("answers", "{}"))
        if not isinstance(answers, dict):
            raise ValueError("Javoblar formati noto‘g‘ri.")
        for q in questions:
            answer = str(answers.get(str(q.get("source_number", q["source_row"] - 1)), q.get("correct_original_label") or "")).upper()
            if answer not in LABELS or len(answer) != 1:
                raise ValueError(f"{q['source_row'] - 1}-savol javobini kiriting.")
            q["correct_original_label"] = answer
        fmt = request.POST.get("format", "docx")
        from .workflow import build_variants
        files, mapping, keys = build_variants(title, questions, count, size, fmt)
        monitoring = request.POST.get("monitoring", "").strip()[:100]
        record = MiniTest.objects.create(owner_id=owner, title=title, monitoring=monitoring, mapping=mapping)
        sent = 0
        try:
            for item in files:
                bot_call("sendDocument", {"chat_id": owner}, item)
                sent += 1
            bot_call("sendDocument", {"chat_id": owner}, ("javob_kalitlari.xlsx", keys))
        except ValueError:
            return error(f"Test #{record.pk} saqlandi. {sent} ta variant yuborildi. Telegramga yuborishda xato chiqdi.", 502)
        return JsonResponse({"id": record.pk, "sent": sent})
    except (ValueError, OSError, TypeError, KeyError) as exc:
        return error(exc)


@csrf_exempt
@require_POST
def check(request):
    try:
        owner = user_id(request)
    except (ValueError, TypeError, KeyError):
        return error("Telegram orqali ruxsat berilmagan.", 403)
    try:
        from .workflow import get_mapping
        mapping = get_mapping(owner, request.POST["test_id"])
        uploads = request.FILES.getlist("files")
        if uploads:
            from concurrent.futures import ThreadPoolExecutor
            from exams.services.word_native_omr import process_answer_sheet_image_bytes
            from exams.services.handwriting import temporary_name_crop

            scans = mini_scan_files(uploads)
            if not mapping:
                raise ValueError("Test javob kaliti topilmadi.")
            size = len(next(iter(mapping.values())))

            def process(item):
                name, content = item
                try:
                    result = process_answer_sheet_image_bytes(content, size)
                    sheets = result.get("sheets") or [result]
                    crop = temporary_name_crop(content)
                    rows = []
                    for sheet in sheets:
                        warning = sheet.get("quality_warning") or result.get("quality_warning")
                        variant = str(sheet.get("variant_number") or sheet.get("id_number") or "")
                        row = {"file": name, "variant": variant, "id": sheet.get("id_number"),
                               "name_preview": crop}
                        if warning or variant not in mapping:
                            row["error"] = warning or "Variant aniqlanmadi. Varaqni qayta suratga oling."
                        else:
                            detected = sheet.get("detected_answers") or {}
                            details = [{"number": n, "given": detected.get(n, "BLANK"),
                                        "correct": v["answer"], "ok": detected.get(n) == v["answer"]}
                                       for n, v in mapping[variant].items()]
                            details.sort(key=lambda d: int(d["number"]))
                            row.update(correct=sum(d["ok"] for d in details), total=len(details), details=details)
                        rows.append(row)
                    return rows
                except Exception:
                    return [{"file": name, "error": "Rasmni o‘qib bo‘lmadi. Varaq to‘liq ko‘rinishini tekshiring."}]

            with ThreadPoolExecutor(max_workers=min(4, len(scans))) as pool:
                results = [row for batch in pool.map(process, scans) for row in batch]
            return JsonResponse({"results": results})
        detected = {}
        if request.FILES.get("image"):
            image = request.FILES["image"]
            if image.size > 12 * 1024 * 1024:
                raise ValueError("Rasm 12 MB dan oshmasin.")
            from exams.services.word_native_omr import process_answer_sheet_image_bytes
            size = len(next(iter(mapping.values())))
            result = process_answer_sheet_image_bytes(image.read(), size)
            if result.get("quality_warning"):
                raise ValueError(result["quality_warning"])
            variant = str(request.POST.get("variant") or result.get("variant_number"))
            detected = result.get("detected_answers", {})
        else:
            variant = str(request.POST.get("variant", ""))
            detected = json.loads(request.POST.get("answers", "{}"))
        if variant not in mapping or not isinstance(detected, dict):
            raise ValueError("Variant topilmadi. Variant raqamini tekshiring.")
        key = mapping[variant]
        details = [{"number": n, "given": detected.get(n, "BLANK"),
                    "correct": row["answer"], "ok": detected.get(n) == row["answer"]}
                   for n, row in key.items()]
        details.sort(key=lambda item: int(item["number"]))
        return JsonResponse({"correct": sum(x["ok"] for x in details), "total": len(details),
                             "variant": variant, "details": details})
    except (ValueError, OSError, KeyError, TypeError, MiniTest.DoesNotExist) as exc:
        return error("Test topilmadi yoki ma’lumotlar noto‘g‘ri." if isinstance(exc, MiniTest.DoesNotExist) else exc)


@csrf_exempt
@require_POST
def tests(request):
    try:
        owner = user_id(request)
    except (ValueError, TypeError, KeyError):
        return error("Telegram orqali ruxsat berilmagan.", 403)
    from .workflow import available_tests
    return JsonResponse({"tests": available_tests(owner)})
