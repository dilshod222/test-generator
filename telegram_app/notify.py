"""Test yaratilgach, bot egasining chatiga savollar va javob kalitini yuboradi."""
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor

from django.db import close_old_connections, transaction

from .models import AllowedUser
from .service import bot_call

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
    from exams.services.word_answer_keys import test_key_ready
    from exams.services.word_native_zip_builder import build_combined_questions_pdf_from_saved_variants
    from exams.web_views.word_native import build_answer_keys_excel

    test = WordNativeTest.objects.filter(pk=test_id).first()
    if not test:
        return
    chats = list(AllowedUser.objects.filter(account_id=test.owner_id).values_list("user_id", flat=True))
    ready = test_key_ready(test)
    if not chats or not (created or ready):
        return
    name = re.sub(r'[\\/:*?"<>|\r\n]+', " ", test.title).strip()[:80] or "test"
    documents = []
    text = (f"“{test.title}” testi tayyor.\n{test.question_count} ta savol, {test.variant_count} ta variant."
            if created else f"“{test.title}” testining javob kaliti saqlandi.")
    if created:
        try:
            pdf = build_combined_questions_pdf_from_saved_variants(test)
            pdf = pdf.getvalue() if hasattr(pdf, "getvalue") else bytes(pdf)
            if len(pdf) <= MAX_FILE:
                documents.append((f"{name} - savollar.pdf", pdf))
            else:
                text += "\nSavollar fayli Telegram uchun juda katta, uni ilovadan yuklab oling."
        except Exception:
            logger.exception("Test %s savollari PDF bo'lmadi", test_id)
            text += "\nSavollar faylini tayyorlab bo‘lmadi, uni ilovadan yuklab oling."
    if ready:
        rows = [{"variant": v.variant_number, "question_number": int(number), "correct_answer": answer}
                for v in test.variants.all() for number, answer in v.answer_key.items()]
        documents.append((f"{name} - javob kaliti.xlsx", build_answer_keys_excel(test.title, rows).getvalue()))
    else:
        text += "\nJavob kaliti hali to‘liq emas. Javoblarni ilovada saqlasangiz, kalitni ham yuboraman."
    for chat in chats:
        try:
            bot_call("sendMessage", {"chat_id": chat, "text": text})
            for document in documents:
                bot_call("sendDocument", {"chat_id": chat}, document)
        except ValueError:
            logger.warning("Test %s bitta chatga yuborilmadi", test_id)
