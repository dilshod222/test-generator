"""Telegram chat workflow. Files remain in Telegram until needed."""
import json
import os
import re
import tempfile
import threading
import urllib.request
from pathlib import Path

from django.db import close_old_connections

from .models import ChatState, MiniTest
from .service import bot_call


def send(chat, text, buttons=None):
    payload = {"chat_id": chat, "text": text}
    if buttons:
        payload["reply_markup"] = {"inline_keyboard": [
            [{"text": label, "callback_data": data}] for label, data in buttons
        ]}
    bot_call("sendMessage", payload)


def menu(chat):
    send(chat, "Test Generator. Kerakli bo‘limni tanlang.", [
        ("Test yaratish", "create"), ("Javoblarni tekshirish", "check"),
    ])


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
        except Exception:
            try:
                state(chat)
                send(chat, "Amal bajarilmadi. Fayl va sozlamalarni tekshirib qayta urinib ko‘ring.")
                menu(chat)
            except Exception:
                pass
        finally:
            close_old_connections()
    threading.Thread(target=run, daemon=True).start()


def generate(chat, data, count, fmt):
    from exams.web_views.word_native import (
        parse_native_questions_from_docx, build_variant_docx, build_answer_keys_excel,
    )
    from exams.api_views.word_native_generation import build_test_bank_question_sets
    from exams.services.word_native_zip_builder import convert_docx_items_to_pdf_bytes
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
    groups = build_test_bank_question_sets(questions, count, len(questions))
    files, mapping, rows = [], {}, []
    for n, group in enumerate(groups, 1):
        doc, answer_rows = build_variant_docx(data["title"], n, group, True, True, True)
        files.append({"key": f"variant_{n}", "docx_bytes": doc.getvalue()})
        mapping[str(n)] = {str(r["question_number"]): {
            "source": str(r["source_number"]), "answer": r["correct_answer"],
            "options": [o["original_label"] for o in r["options"]],
        } for r in answer_rows}
        rows.extend(answer_rows)
    pdfs = convert_docx_items_to_pdf_bytes(files)[0] if fmt == "pdf" else {}
    if fmt == "pdf" and any(f["key"] not in pdfs for f in files):
        raise ValueError("PDF tayyorlanmadi.")
    record = MiniTest.objects.create(owner_id=chat, title=data["title"], mapping=mapping)
    for f in files:
        bot_call("sendDocument", {"chat_id": chat},
                 (f"{f['key']}.{fmt}", pdfs[f["key"]] if fmt == "pdf" else f["docx_bytes"]))
    bot_call("sendDocument", {"chat_id": chat},
             ("javob_kalitlari.xlsx", build_answer_keys_excel(data["title"], rows).getvalue()))
    state(chat)
    send(chat, f"Test #{record.pk} yaratildi.")
    menu(chat)


def check(chat, data, file_id):
    from exams.services.word_native_omr import process_answer_sheet_image_bytes
    record = MiniTest.objects.get(pk=data["test_id"], owner_id=chat)
    result = process_answer_sheet_image_bytes(download(file_id), len(next(iter(record.mapping.values()))))
    if result.get("quality_warning"):
        send(chat, result["quality_warning"])
        return
    variant = str(result.get("variant_number"))
    if variant not in record.mapping:
        send(chat, "Variant topilmadi. Rasmni to‘liq va tiniq yuboring.")
        return
    given = result.get("detected_answers", {})
    key = record.mapping[variant]
    correct = [n for n, row in key.items() if given.get(n) == row["answer"]]
    wrong = [n for n in key if n not in correct]
    send(chat, f"Variant {variant}: {len(correct)}/{len(key)}\nTo‘g‘ri: {', '.join(correct) or '—'}\nXato: {', '.join(wrong) or '—'}")
    state(chat)
    menu(chat)


def handle(update):
    callback = update.get("callback_query")
    message = (callback or {}).get("message") if callback else update.get("message")
    if not message:
        return
    chat_info = message.get("chat", {})
    chat = chat_info.get("id")
    sender = (callback.get("from") if callback else message.get("from")) or {}
    if chat_info.get("type") != "private" or sender.get("id") != chat:
        return
    allowed = {s.strip() for s in os.getenv("TELEGRAM_ALLOWED_IDS", "").split(",")}
    if str(chat) not in allowed:
        if message.get("text", "").startswith("/start"):
            send(chat, f"Bu hisobga ruxsat yo‘q. Telegram ID: {chat}")
        return
    data = (ChatState.objects.filter(owner_id=chat).values_list("data", flat=True).first() or {})
    if callback:
        bot_call("answerCallbackQuery", {"callback_query_id": callback["id"]})
        action = callback.get("data", "")
        if action == "create":
            state(chat, step="file")
            send(chat, "Word (.docx) faylni shu chatga yuboring.")
        elif action == "check":
            tests = list(MiniTest.objects.filter(owner_id=chat).order_by("-created_at")[:10])
            if not tests:
                send(chat, "Avval test yarating.")
            else:
                send(chat, "Testni tanlang.", [(t.title[:45], f"test:{t.pk}") for t in tests])
        elif action.startswith("test:") and action[5:].isdigit():
            if MiniTest.objects.filter(pk=int(action[5:]), owner_id=chat).exists():
                state(chat, step="scan", test_id=int(action[5:]))
                send(chat, "Javob varaqasi rasmini yuboring.")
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
    if text in ("/start", "/menu", "/cancel"):
        state(chat)
        menu(chat)
    elif data.get("step") == "file" and message.get("document"):
        doc = message["document"]
        name = Path(doc.get("file_name", "test.docx")).name
        if Path(name).suffix.lower() != ".docx" or doc.get("file_size", 0) > 12 * 1024 * 1024:
            send(chat, "12 MB gacha DOCX fayl yuboring.")
            return
        state(chat, step="count", file_id=doc["file_id"], suffix=".docx", title=Path(name).stem[:160])
        send(chat, "Nechta variant kerak?", [(str(n), f"count:{n}") for n in (1, 3, 5, 10)])
    elif data.get("step") == "answers" and text:
        answers = dict(re.findall(r"(\d+)\s*[-:]\s*([ABCDabcd])", text))
        if answers:
            data["answers"] = {k: v.upper() for k, v in answers.items()}
            state(chat, step="working")
            background(chat, generate, data, data["count"], data["format"])
    elif data.get("step") == "scan":
        file_id = (message.get("photo") or [{}])[-1].get("file_id") or message.get("document", {}).get("file_id")
        if file_id:
            background(chat, check, data, file_id)
