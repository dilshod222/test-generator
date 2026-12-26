import json
import os
import tempfile
from pathlib import Path

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import MiniTest
from .service import authenticated_user, bot_call

LABELS = "ABCD"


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
        message = update.get("message", {})
        chat = message.get("chat", {})
        if chat.get("type") == "private" and message.get("text", "").startswith("/start"):
            allowed = {x.strip() for x in os.getenv("TELEGRAM_ALLOWED_IDS", "").split(",")}
            chat_id = chat.get("id")
            if str(chat_id) not in allowed:
                bot_call("sendMessage", {"chat_id": chat_id, "text": f"Bu hisobga ruxsat berilmagan. Telegram ID raqamingiz: {chat_id}"})
            else:
                url = os.getenv("TELEGRAM_WEBAPP_URL") or os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/") + "/telegram/app/"
                if not url.startswith("https://"):
                    return error("Mini ilova manzili sozlanmagan.", 503)
                bot_call("sendMessage", {"chat_id": chat_id, "text": "Test Generator platformasini oching.",
                    "reply_markup": {"inline_keyboard": [[{"text": "Test tuzish platformasi", "web_app": {"url": url}}]]}})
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
        return JsonResponse({"questions": [{"number": str(q["source_number"]),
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
        from exams.web_views.word_native import build_variant_docx, build_answer_keys_excel
        from exams.api_views.word_native_generation import build_test_bank_question_sets
        from exams.services.word_native_zip_builder import convert_docx_items_to_pdf_bytes
        title = request.POST.get("title", "").strip()[:160]
        count = int(request.POST.get("variants", "1"))
        size = int(request.POST.get("count", "0"))
        if not title or not 1 <= count <= 10 or not 1 <= size <= 60:
            raise ValueError("Nom, 1–10 variant va 1–60 savol kiriting.")
        questions = parse_upload(request)
        answers = json.loads(request.POST.get("answers", "{}"))
        if not isinstance(answers, dict):
            raise ValueError("Javoblar formati noto‘g‘ri.")
        for q in questions:
            answer = str(answers.get(str(q["source_number"]), q.get("correct_original_label") or "")).upper()
            if answer not in LABELS or len(answer) != 1:
                raise ValueError(f"{q['source_number']}-savol javobini kiriting.")
            q["correct_original_label"] = answer
        groups = build_test_bank_question_sets(questions, count, size)
        files, mapping, rows = [], {}, []
        for number, group in enumerate(groups, 1):
            document, answer_rows = build_variant_docx(title, number, group, True, True, True)
            files.append({"key": f"variant_{number}", "docx_bytes": document.getvalue()})
            mapping[str(number)] = {str(row["question_number"]): {
                "source": str(row["source_number"]), "answer": row["correct_answer"],
                "options": [option["original_label"] for option in row["options"]]
            } for row in answer_rows}
            rows.extend(answer_rows)
        fmt = request.POST.get("format", "docx")
        if fmt not in ("docx", "pdf"):
            raise ValueError("Fayl turi noto‘g‘ri.")
        pdfs = {}
        if fmt == "pdf":
            pdfs, _ = convert_docx_items_to_pdf_bytes(files)
            if any(item["key"] not in pdfs for item in files):
                raise ValueError("PDF tayyorlanmadi. Word formatini tanlab ko‘ring.")
        monitoring = request.POST.get("monitoring", "").strip()[:100]
        record = MiniTest.objects.create(owner_id=owner, title=title, monitoring=monitoring, mapping=mapping)
        sent = 0
        try:
            for item in files:
                data = pdfs[item["key"]] if fmt == "pdf" else item["docx_bytes"]
                bot_call("sendDocument", {"chat_id": owner},
                         (f"{item['key']}.{fmt}", data))
                sent += 1
            key_file = build_answer_keys_excel(title=title, all_answer_rows=rows)
            bot_call("sendDocument", {"chat_id": owner}, ("javob_kalitlari.xlsx", key_file.getvalue()))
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
        record = MiniTest.objects.get(pk=int(request.POST["test_id"]), owner_id=owner)
        mapping = record.mapping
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
    return JsonResponse({"tests": [{"id": t.pk, "title": t.title, "monitoring": t.monitoring,
        "variants": list(t.mapping), "created": t.created_at.isoformat()}
        for t in MiniTest.objects.filter(owner_id=owner).order_by("-created_at")[:100]]})
