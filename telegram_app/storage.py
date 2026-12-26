"""Serverda joy tejash: katta fayllar Telegramda, bazada faqat tekshirish uchun kerakli ma'lumot.

Bot tiklash faylini yuborgach, uning Telegramdagi raqami (file_id) saqlanadi va
testning Word fayllari hamda rasmlari serverdan o'chadi. Fayl yana kerak bo'lsa,
u Telegramdan olinib, o'z joyiga qaytariladi va ishlatilmay qolgach yana o'chadi.
Javob kaliti, variantlar tartibi va natijalar hech qachon o'chirilmaydi.
"""
import functools
import hashlib
import json
import logging
import os
import re
import time
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone

from exams.scope import owned_by_everyone

from .models import TestFile
from .service import bot_call, download_file

logger = logging.getLogger(__name__)
MAX_DOWNLOAD = 19 * 1024 * 1024  # bot Telegramdan 20 MB gacha fayl ola oladi
IDLE = timedelta(hours=1)
CACHE_LIMIT = int(os.getenv("CACHE_LIMIT_MB", "3000")) * 1024 * 1024  # tayyor PDF va ZIP nusxalari uchun joy
CACHE_FOLDERS = ("questions_pdf", "zip", "answer_sheets")


class ArchiveError(ValueError):
    pass


def signature(test):
    """Test o'zgarsa, Telegramdagi nusxa eskirgan bo'ladi va hech narsa o'chirilmaydi."""
    rows = list(test.variants.order_by("pk").values_list("pk", "variant_number", "docx_file", "answer_key"))
    return hashlib.sha256(json.dumps([test.title, test.original_file.name, rows], sort_keys=True).encode()).hexdigest()


def remember(test_id, sign, file_id, size):
    """Faqat Telegram faylni qabul qilgandan keyin chaqiriladi."""
    if not file_id or size > MAX_DOWNLOAD:
        return
    TestFile.objects.update_or_create(test_id=test_id, defaults={
        "file_id": file_id, "signature": sign, "local": True, "used_at": timezone.now()})
    release(test_id)


def _contents(row):
    yield row.get("question_content")
    for option in row.get("options") or []:
        yield option.get("content")


def _strip_images(rows):
    changed = False
    for row in rows or []:
        for content in _contents(row):
            for image in (content or {}).get("images") or []:
                if isinstance(image, dict) and image.pop("data_url", None):
                    image["archived"] = changed = True
    return changed


def _files(test, variants):
    return [field for field in (test.original_file, *(v.docx_file for v in variants)) if field and field.name]


def release(test_id):
    """Telegramda nusxasi bor testning katta fayllarini serverdan o'chiradi."""
    from exams.models import WordNativeTest
    with owned_by_everyone(), transaction.atomic():
        saved = TestFile.objects.select_for_update().filter(test_id=test_id, local=True).first()
        test = WordNativeTest.objects.select_for_update().filter(pk=test_id).first()
        if not saved or not test:
            return False
        if saved.signature != signature(test):
            saved.delete()
            return False
        variants = list(test.variants.all())
        for variant in variants:
            if _strip_images(variant.answer_rows):
                variant.save(update_fields=["answer_rows"])
        saved.local = False
        saved.save(update_fields=["local"])
        names = [(field.storage, field.name) for field in _files(test, variants)]
        shared = {name for _, name in names if WordNativeTest.objects.filter(original_file=name).exclude(pk=test_id).exists()}

        def remove():
            for storage, name in names:
                if name not in shared:
                    try:
                        storage.delete(name)
                    except OSError:
                        logger.warning("Fayl o'chmadi, keyinroq o'chadi: %s", name)
        transaction.on_commit(remove)
    return True


def ensure(test_id):
    """Test fayllari serverda bo'lmasa, Telegramdan qaytaradi."""
    from exams.models import WordNativeTest
    from exams.services.test_backup import read_backup
    saved = TestFile.objects.filter(test_id=test_id).first()
    if not saved:
        return
    now = timezone.now()
    if saved.local:
        if now - saved.used_at > IDLE / 6:
            TestFile.objects.filter(pk=saved.pk).update(used_at=now)
            saved = TestFile.objects.filter(pk=saved.pk).first()
        if saved and saved.local:
            return
    try:
        data = download_file(saved.file_id)
    except ValueError:
        raise ArchiveError("Test fayllarini Telegramdan olib bo‘lmadi. Birozdan keyin qayta urinib ko‘ring.") from None
    with owned_by_everyone(), transaction.atomic():
        saved = TestFile.objects.select_for_update().filter(test_id=test_id).first()
        test = WordNativeTest.objects.select_for_update().filter(pk=test_id).first()
        if not saved or not test or saved.local:
            return
        try:
            manifest, original, documents = read_backup(BytesIO(data))
        except ValueError as error:
            raise ArchiveError(str(error)) from error
        rows = {item["variant_number"]: item["answer_rows"] for item in manifest["variants"]}
        for variant in test.variants.all():
            if variant.variant_number not in rows:
                raise ArchiveError("Test Telegramdagi nusxasidan farq qiladi.")
            full = {row.get("question_number"): row for row in rows[variant.variant_number]}
            changed = False
            for row in variant.answer_rows or []:
                if any(image.get("archived") for content in _contents(row)
                       for image in (content or {}).get("images") or [] if isinstance(image, dict)):
                    source = full.get(row.get("question_number"), {})
                    if str(source.get("source_id")) != str(row.get("source_id")):
                        raise ArchiveError("Test Telegramdagi nusxasidan farq qiladi.")
                    row["question_content"] = source.get("question_content")
                    contents = {option.get("label"): option.get("content") for option in source.get("options") or []}
                    for option in row.get("options") or []:
                        option["content"] = contents.get(option.get("label"), option.get("content"))
                    changed = True
            if changed:
                variant.save(update_fields=["answer_rows"])
            _put(variant.docx_file, documents.get(variant.variant_number))
        _put(test.original_file, original)
        TestFile.objects.filter(pk=saved.pk).update(local=True, used_at=now)


def _put(field, data):
    if field and field.name and data is not None and not field.storage.exists(field.name):
        name = field.storage.save(field.name, ContentFile(data))
        if name != field.name:
            field.storage.delete(name)
            raise ArchiveError("Test fayllarini joyiga qaytarib bo‘lmadi.")


def _cached_files():
    root = os.path.join(settings.MEDIA_ROOT, "word_native", "cache")
    for folder in CACHE_FOLDERS:
        top = os.path.join(root, folder)
        for base, _, files in os.walk(top, topdown=False):
            for name in files:
                path = os.path.join(base, name)
                inside = os.path.relpath(path, top).split(os.sep)[0]
                owner = re.match(r"(?:test|questions_only)_([0-9]+)_", inside)
                try:
                    if owner:
                        info = os.stat(path)
                        yield info.st_mtime, info.st_size, path, int(owner[1])
                except OSError:
                    pass


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        return


def clear_cache(limit=None):
    """O'chirilgan testlarning nusxalarini va joy yetmasa, eng uzoq ishlatilmaganlarini o'chiradi.

    Tayyor nusxalar qoladi: aks holda har bir yuklash 10-30 soniya qayta tayyorlanadi."""
    from exams.models import WordNativeTest
    with owned_by_everyone():
        tests = set(WordNativeTest.objects.values_list("pk", flat=True))
    files, used = [], 0
    for item in _cached_files():
        if item[3] in tests or time.time() - item[0] < 3600:
            files.append(item)
            used += item[1]
        else:
            _remove(item[2])
    for _, size, path, _ in sorted(files):
        if used <= (CACHE_LIMIT if limit is None else limit):
            break
        _remove(path)
        used -= size
    return used


def sweep():
    """Bir soat ishlatilmagan asl fayllar Telegramda qoladi. Bot kuzatuvchisi vaqti-vaqti bilan chaqiradi."""
    for test_id in list(TestFile.objects.filter(local=True, used_at__lt=timezone.now() - IDLE)
                        .values_list("test_id", flat=True)):
        release(test_id)
    return clear_cache()


def with_files(view, methods=("GET", "POST", "PUT", "PATCH")):
    """Fayl kerak bo'ladigan sahifalar uchun: avval fayllarni joyiga qaytaradi."""
    @functools.wraps(view)
    def wrapped(request, *args, **kwargs):
        from exams.models import WordNativeScanSession, WordNativeTest, WordNativeVariant
        if request.method in methods:
            if "session_id" in kwargs:
                test_id = WordNativeScanSession.objects.filter(pk=kwargs["session_id"]).values_list("native_test_id", flat=True).first()
            elif "test_id" in kwargs:
                test_id = WordNativeTest.objects.filter(pk=kwargs["test_id"]).values_list("pk", flat=True).first()
            else:
                test_id = WordNativeVariant.objects.filter(pk=kwargs["variant_id"]).values_list("native_test_id", flat=True).first()
            try:
                if test_id:
                    ensure(test_id)
            except ArchiveError as error:
                return JsonResponse({"detail": str(error)}, status=503)
        return view(request, *args, **kwargs)
    return wrapped
