"""Test yaratilgach, bot egasining chatiga savollar va javob kalitini yuboradi."""
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor

from django.db import close_old_connections, transaction

from .models import AllowedUser
from .service import bot_call
from .storage import ensure, remember, signature

logger = logging.getLogger(__name__)
MAX_FILE = 49 * 1024 * 1024  # Telegram botlar uchun chegara: 50 MB
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="telegram-notify")


def notify_test(test, created):
    """created=True: savollar va kalit; False: javoblar keyin saqlanganda faqat kalit."""
    if os.getenv("TELEGRAM_BOT_TOKEN") and test.owner_id:
        test_id = test.pk
        transaction.on_commit(lambda: _worker.submit(_run, test_id, created))


def _run(test_id, created):
    close_old_connections()
    try:
        send_test(test_id, created)
    except Exception:
        logger.exception("Test %s botga yuborilmadi", test_id)
    finally:
        close_old_connections()


def send_test(test_id, created):
    from exams.models import WordNativeTest
    from exams.services.test_backup import EXTENSION, build_backup
    from exams.services.word_answer_keys import test_key_ready
    from exams.services.word_native_zip_builder import QuestionsTooLong, build_combined_questions_pdf_from_saved_variants
    from exams.web_views.word_native import build_answer_keys_excel

    test = WordNativeTest.objects.filter(pk=test_id).first()
    if not test:
        return
    chats = list(AllowedUser.objects.filter(account_id=test.owner_id).values_list("user_id", flat=True))
    ready = test_key_ready(test)
    if not chats or not (created or ready):
        return
    name = re.sub(r'[\\/:*?"<>|\r\n]+', " ", test.title).strip()[:80] or "test"

    def send(method, payload, document=None):
        delivered = None
        for chat in chats:
            try:
                result = bot_call(method, {"chat_id": chat, **payload}, *([document] if document else []))
                delivered = delivered or result
            except ValueError:
                logger.warning("Test %s bitta chatga yuborilmadi (%s)", test_id, method)
        return delivered

    def send_file(filename, content):
        if len(content) > MAX_FILE:
            send("sendMessage", {"text": f"{filename} Telegram uchun juda katta, uni ilovadan yuklab oling."})
        else:
            return send("sendDocument", {}, (filename, content))

    # Savollar PDF'i bir daqiqagacha tayyorlanadi, xabar esa darhol boradi.
    if created:
        send("sendMessage", {"text": (
            f"“{test.title}” testi tayyor.\n{test.question_count} ta savol, {test.variant_count} ta variant.\n"
            "Fayllar hozir birin-ketin keladi: savollar"
            + (", javob kaliti va tiklash fayli." if ready else " va tiklash fayli.\nJavob kaliti hali to‘liq emas. "
               "Javoblarni ilovada saqlasangiz, kalitni ham yuboraman."))})
        try:
            try:
                pdf = build_combined_questions_pdf_from_saved_variants(test)
            except QuestionsTooLong:
                pdf = build_combined_questions_pdf_from_saved_variants(test, include_title=False)
                send("sendMessage", {"text": "Bu testda savollar uzun, bitta variant ikki betga sig‘madi. "
                                             "Savollar to‘liq, lekin titul varaqsiz keladi."})
            send_file(f"{name} - savollar.pdf", pdf.getvalue() if hasattr(pdf, "getvalue") else bytes(pdf))
        except Exception:
            logger.exception("Test %s savollari PDF bo'lmadi", test_id)
            send("sendMessage", {"text": "Savollar faylini tayyorlab bo‘lmadi, uni ilovadan yuklab oling."})
    else:
        send("sendMessage", {"text": f"“{test.title}” testining javob kaliti saqlandi. Kalit va yangi tiklash fayli:"})
    if ready:
        try:
            rows = [{"variant": v.variant_number, "question_number": int(number), "correct_answer": answer}
                    for v in test.variants.all() for number, answer in v.answer_key.items()]
            send_file(f"{name} - javob kaliti.xlsx", build_answer_keys_excel(test.title, rows).getvalue())
        except Exception:
            logger.exception("Test %s kaliti bo'lmadi", test_id)
            send("sendMessage", {"text": "Javob kaliti faylini tayyorlab bo‘lmadi, uni ilovadan yuklab oling."})
    try:
        ensure(test_id)
        test = WordNativeTest.objects.get(pk=test_id)
        sign, backup = signature(test), build_backup(test)
        message = send_file(f"{name} - tiklash fayli.{EXTENSION}", backup)
        if created:
            send("sendMessage", {"text": "Tiklash faylini saqlab qo‘ying yoki boshqa odamga yuboring. U “Testni tiklash” "
                                         "tugmasi orqali shu testni xuddi shu variantlar va javoblar bilan ochadi."})
    except Exception:
        logger.exception("Test %s tiklash fayli bo'lmadi", test_id)
        send("sendMessage", {"text": "Tiklash faylini tayyorlab bo‘lmadi."})
        return
    # Telegram faylni qabul qildi: endi serverdagi katta nusxalar kerak emas.
    if ready and message:
        remember(test_id, sign, message.get("document", {}).get("file_id"), len(backup))
