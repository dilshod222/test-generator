"""Test yaratilgach, bot egasining chatiga savollar va javob kalitini yuboradi."""
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.db import close_old_connections, transaction
from django.db.models import F, Q
from django.utils import timezone

from .models import AllowedUser, PendingTest
from .service import bot_call
from .storage import ensure, remember, signature

logger = logging.getLogger(__name__)
RETRY_AFTER, MAX_ATTEMPTS = timedelta(minutes=5), 5
MAX_FILE = 49 * 1024 * 1024  # Telegram botlar uchun chegara: 50 MB
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="telegram-notify")


def notify_test(test, created):
    """created=True: savollar, kalit va tiklash fayli; False: javoblar keyin saqlanganda kalit va tiklash fayli."""
    if not AllowedUser.objects.filter(account_id=test.owner_id, account__isnull=False).exists():
        return
    # Navbat bazada turadi: server qayta ishga tushsa ham fayllar yo'qolmaydi.
    here = bool(os.getenv("TELEGRAM_BOT_TOKEN"))
    pending = PendingTest.objects.filter(test=test).first()
    PendingTest.objects.update_or_create(test=test, defaults={
        "created": created or bool(pending and pending.created), "attempts": 0,
        "taken_at": timezone.now() if here else None})
    if here:
        test_id = test.pk
        transaction.on_commit(lambda: _worker.submit(_run, test_id))


def send_pending():
    """Yuborilmay qolgan testlar. Bot kuzatuvchisi har bir necha soniyada chaqiradi."""
    waiting = Q(taken_at=None) | Q(taken_at__lt=timezone.now() - RETRY_AFTER)
    PendingTest.objects.filter(waiting, attempts__gte=MAX_ATTEMPTS).delete()
    for test_id in list(PendingTest.objects.filter(waiting).values_list("pk", flat=True)):
        if PendingTest.objects.filter(waiting, pk=test_id).update(taken_at=timezone.now()):
            _run(test_id)


def _run(test_id):
    close_old_connections()
    try:
        pending = PendingTest.objects.filter(pk=test_id).first()
        if not pending:
            return
        PendingTest.objects.filter(pk=test_id).update(attempts=F("attempts") + 1)
        if send_test(test_id, pending.created) is not False:
            # Shu orada yangi o'zgarish navbatga qo'yilgan bo'lsa, u qoladi.
            PendingTest.objects.filter(pk=test_id, taken_at=pending.taken_at).delete()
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
                delivered = result if delivered is None else delivered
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
        if send("sendMessage", {"text": (
            f"“{test.title}” testi tayyor.\n{test.question_count} ta savol, {test.variant_count} ta variant.\n"
            "Fayllar hozir birin-ketin keladi: savollar"
            + (", javob kaliti va tiklash fayli." if ready else " va tiklash fayli.\nJavob kaliti hali to‘liq emas. "
               "Javoblarni ilovada saqlasangiz, kalitni ham yuboraman."))}) is None:
            return False  # Telegramga ulanib bo'lmadi, keyinroq qayta uriniladi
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
