"""Telegram chat workflow. Files remain in Telegram until needed."""
import contextvars
import json
import os
import re
import tempfile
import threading
import urllib.request
from pathlib import Path

from django.db import close_old_connections

from .models import AppButton, ChatState, MiniTest
from .workflow import available_tests, get_mapping, build_variants
from .service import account_id, bot_call


def send(chat, text, buttons=None):
    payload = {"chat_id": chat, "text": text}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [
            [{"text": label, "callback_data": data}] for label, data in [*buttons, ("Bosh menyu", "menu")]
        ]}
    bot_call("sendMessage", payload)


def app_markup(url):
    return {"inline_keyboard": [[{"text": "Test Generator", "web_app": {"url": url}}]]}


def send_app_button(chat, text):
    """Ilova tugmasi chatda bitta bo'ladi: oldingi xabardan olib tashlanadi."""
    # Menyu tugmasini Telegram bir necha daqiqa eski manzil bilan qaytaradi, webhook esa doim yangi.
    site, webhook, _ = (bot_call("getWebhookInfo").get("url") or "").partition("/telegram/webhook/")
    url = site + "/telegram/app/"
    if not webhook:
        bot_call("sendMessage", {"chat_id": chat, "text": text})
        return
    sent = bot_call("sendMessage", {"chat_id": chat, "text": text, "reply_markup": app_markup(url)})
    old = AppButton.objects.filter(chat_id=chat).first()
    AppButton.objects.update_or_create(chat_id=chat, defaults={"message_id": sent["message_id"]})
    if old:
        try:
            bot_call("editMessageReplyMarkup", {"chat_id": chat, "message_id": old.message_id})
        except ValueError:
            pass  # xabar o'chirilgan bo'lishi mumkin


def menu(chat):
    bot_call("sendMessage", {
        "chat_id": chat, "text": "Test Generator. Kerakli bo‘limni tanlang.",
        "reply_markup": {"keyboard": [
            [{"text": "Test yaratish"}, {"text": "Javoblarni tekshirish"}],
            [{"text": "Bosh menyu"}],
        ], "resize_keyboard": True, "is_persistent": True},
    })


def select_tests(chat, page=0):
    tests = available_tests(chat)
    page = max(0, min(page, max(0, (len(tests) - 1) // 8)))
    if not tests:
        send(chat, "Hozircha test yo‘q. Avval test yarating.")
        menu(chat)
        return
    buttons = [((t["monitoring"] + " " + t["title"]).strip()[:45], f'test:{t["id"]}')
               for t in tests[page * 8:(page + 1) * 8]]
    if page:
        buttons.append(("← Oldingi", f"page:{page - 1}"))
    if (page + 1) * 8 < len(tests):
        buttons.append(("Keyingi →", f"page:{page + 1}"))
    send(chat, f"Testni tanlang · {page + 1}-sahifa", buttons)


def state(chat, **data):
    ChatState.objects.update_or_create(owner_id=chat, defaults={"data": data})


def download(file_id):
    info = bot_call("getFile", {"file_id": file_id})
    if info.get("file_size", 0) > 12 * 1024 * 1024:
        raise ValueError("Fayl 12 MB dan oshmasin.")
    path = info["file_path"]
    if not re.fullmatch(r"[a-zA-Z0-9_./-]+", path) or ".." in path:
        raise ValueError("Fayl manzili noto‘g‘ri.")
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{path}", timeout=60) as response:
        data = response.read(12 * 1024 * 1024 + 1)
    if len(data) > 12 * 1024 * 1024:
        raise ValueError("Fayl 12 MB dan oshmasin.")
    return data


def background(chat, function, *args):
    def run():
        close_old_connections()
        try:
            function(chat, *args)
        except ValueError as exc:
            state(chat)
            send(chat, f"Amal bajarilmadi. {exc}")
            menu(chat)
        except Exception:
            try:
                state(chat)
                send(chat, "Amal bajarilmadi. Fayl va sozlamalarni tekshirib qayta urinib ko‘ring.")
                menu(chat)
            except Exception:
                pass
        finally:
            close_old_connections()
    # Fon oqimi ham faqat shu odamning testlarini ko'rsin.
    threading.Thread(target=contextvars.copy_context().run, args=(run,), daemon=True).start()


def generate(chat, data, count, fmt):
    from exams.web_views.word_native import parse_native_questions_from_docx
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / ("source" + data["suffix"])
        path.write_bytes(download(data["file_id"]))
        questions = parse_native_questions_from_docx(path)
    if not questions:
        raise ValueError("Savollar topilmadi.")
    answers = data.get("answers", {})
    for q in questions:
        answer = answers.get(str(q["source_number"])) or q.get("correct_original_label")
        if answer not in ("A", "B", "C", "D"):
            state(chat, **{**data, "step": "answers", "count": count, "format": fmt})
            send(chat, "Javoblarni 1-A, 2-B shaklida yuboring.")
            return
        q["correct_original_label"] = answer
    size = int(data.get("size", 0)) or len(questions)
    if not 1 <= size <= len(questions):
        raise ValueError("Savollar soni fayldagidan oshmasin.")
    files, mapping, keys = build_variants(data["title"], questions, count, size, fmt)
    record = MiniTest.objects.create(owner_id=chat, title=data["title"], mapping=mapping)
    for f in files:
        bot_call("sendDocument", {"chat_id": chat}, f)
    bot_call("sendDocument", {"chat_id": chat}, ("javob_kalitlari.xlsx", keys))
    state(chat)
    send(chat, f"Test #{record.pk} yaratildi.")
    menu(chat)


def check(chat, data, file_id):
    from exams.services.word_native_omr import process_answer_sheet_image_bytes
    from django.core.files.uploadedfile import SimpleUploadedFile
    from .views import mini_scan_files
    mapping = get_mapping(chat, data["test_id"])
    if not mapping:
        raise ValueError("Javob kaliti topilmadi.")
    upload = SimpleUploadedFile(data.get("scan_name", "scan.jpg"), download(file_id))
    for name, content in mini_scan_files([upload]):
        try:
            result = process_answer_sheet_image_bytes(content, len(next(iter(mapping.values()))))
            for sheet in result.get("sheets") or [result]:
                warning = sheet.get("quality_warning") or result.get("quality_warning")
                variant = str(sheet.get("variant_number") or sheet.get("id_number") or "")
                if warning or variant not in mapping:
                    send(chat, f"{name}: " + (warning or "Variant topilmadi. Rasmni to‘liq yuboring."))
                    continue
                given = sheet.get("detected_answers") or {}
                key = mapping[variant]
                correct = [n for n, row in key.items() if given.get(n) == row["answer"]]
                wrong = [n for n in key if n not in correct]
                send(chat, f"{name} · Variant {variant}: {len(correct)}/{len(key)} ({100*len(correct)/len(key):.1f}%)\nTo‘g‘ri: {', '.join(correct) or '—'}\nXato: {', '.join(wrong) or '—'}")
        except Exception:
            send(chat, f"{name}: rasmni o‘qib bo‘lmadi.")
    state(chat)
    menu(chat)


def handle(update):
    from exams.scope import owned_by
    message = (update.get("callback_query") or update).get("message") or {}
    with owned_by(account_id(message.get("chat", {}).get("id") or 0)):
        _handle(update)


def _handle(update):
    callback = update.get("callback_query")
    message = (callback or {}).get("message") if callback else update.get("message")
    if not message:
        return
    chat_info = message.get("chat", {})
    chat = chat_info.get("id")
    sender = (callback.get("from") if callback else message.get("from")) or {}
    if chat_info.get("type") != "private" or sender.get("id") != chat:
        return
    if not account_id(chat):
        send_app_button(chat, "Assalomu alaykum! Tugmani bosing, ro‘yxatdan o‘ting yoki hisobingizga kiring. "
                              "Login bir marta so‘raladi.")
        return
    data = (ChatState.objects.filter(owner_id=chat).values_list("data", flat=True).first() or {})
    if callback:
        bot_call("answerCallbackQuery", {"callback_query_id": callback["id"]})
        action = callback.get("data", "")
        if action == "menu":
            state(chat)
            menu(chat)
        elif action.startswith("page:") and action[5:].isdigit():
            select_tests(chat, int(action[5:]))
        elif action == "create":
            state(chat, step="file")
            send(chat, "Word (.docx) yoki matnli PDF faylni shu chatga yuboring.")
        elif action == "check":
            select_tests(chat)
        elif action.startswith("test:") and action[5:].isdigit():
            if MiniTest.objects.filter(pk=int(action[5:]), owner_id=chat).exists():
                state(chat, step="scan", test_id=int(action[5:]))
                send(chat, "Javob varaqasi rasmini yuboring.")
        elif action.startswith("test:site:") and action[10:].isdigit():
            get_mapping(chat, action[5:])
            state(chat, step="scan", test_id=action[5:])
            send(chat, "Rasmlar yoki ZIP / RAR arxivni yuboring.")
        elif action.startswith("count:") and data.get("step") == "count":
            count = int(action.split(":")[1])
            if 1 <= count <= 10:
                state(chat, **{**data, "step": "format", "count": count})
                send(chat, "Formatni tanlang.", [("Word", "fmt:docx"), ("PDF", "fmt:pdf")])
        elif action in ("fmt:docx", "fmt:pdf") and data.get("step") == "format":
            state(chat, step="working")
            send(chat, "Variantlar tayyorlanmoqda.")
            background(chat, generate, data, data["count"], action.split(":")[1])
        return
    text = message.get("text", "").strip()
    if text.startswith("/start"):
        state(chat)
        send_app_button(chat, "Test Generator. Testlaringiz shu ilovada.")
    elif text in ("/menu", "/cancel", "Bosh menyu"):
        state(chat)
        menu(chat)
    elif text == "Test yaratish":
        state(chat, step="file")
        send(chat, "Word (.docx) yoki matnli PDF faylni yuboring. Jadval bo‘lishi shart emas.")
    elif text == "Javoblarni tekshirish":
        state(chat)
        select_tests(chat)
    elif data.get("step") == "file" and message.get("document"):
        doc = message["document"]
        name = Path(doc.get("file_name", "test.docx")).name
        if Path(name).suffix.lower() not in (".docx", ".pdf") or doc.get("file_size", 0) > 12 * 1024 * 1024:
            send(chat, "12 MB gacha DOCX yoki PDF fayl yuboring.")
            return
        state(chat, step="count", file_id=doc["file_id"], suffix=Path(name).suffix.lower(), title=Path(name).stem[:160])
        send(chat, "Nechta variant kerak?", [(str(n), f"count:{n}") for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)])
    elif data.get("step") == "answers" and text:
        answers = dict(re.findall(r"(\d+)\s*[-:]\s*([ABCDabcd])", text))
        if answers:
            data["answers"] = {k: v.upper() for k, v in answers.items()}
            state(chat, step="working")
            background(chat, generate, data, data["count"], data["format"])
    elif data.get("step") == "scan":
        file_id = (message.get("photo") or [{}])[-1].get("file_id") or message.get("document", {}).get("file_id")
        if file_id:
            name = message.get("document", {}).get("file_name") or "scan.jpg"
            background(chat, check, {**data, "scan_name": name}, file_id)
