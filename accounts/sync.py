"""Botda (serverda) tuzilgan testlarni localhostga olib kelish. Bir tomonlama: serverda hech narsa o'zgarmaydi.

Faqat sayt egasining testlari keladi. Localhostning o'z testlariga tegilmaydi: serverni boshlashda localhostdan
o'tgan testlar yaratilgan vaqti (mikrosoniyagacha) bo'yicha taniladi va qayta olinmaydi.
"""
import hashlib
import json
import threading
from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.dateparse import parse_datetime

from exams.models import WordNativeMonitoring, WordNativeTest, WordNativeVariant
from exams.scope import owned_by
from exams.services.test_backup import TEST_FIELDS, VARIANT_FIELDS, read_backup, restore_backup

from . import remote
from .models import ServerTest

NO_MONITORING = "Botda tuzilgan testlar"
BATCH = 5  # bitta so'rovda ko'pi bilan shuncha test, qolganini sahifa yana so'raydi
_lock = threading.Lock()


# --- serverda ---

def describe(user):
    """Egasining testlari: raqami, yaratilgan vaqti va o'zgarganini bildiradigan imzo."""
    with owned_by(user.pk):
        rows = []
        for test in WordNativeTest.objects.select_related("monitoring").order_by("created_at"):
            variants = list(test.variants.order_by("variant_number").values_list("variant_number", "answer_key", "docx_file"))
            monitoring = test.monitoring.title if test.monitoring else ""
            content = [test.title, test.subject, monitoring, test.original_file.name, test.source_questions, variants]
            rows.append({"id": test.pk, "created": test.created_at.isoformat(), "monitoring": monitoring,
                         "signature": hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()})
        return rows


# --- localhostda ---

def pull(user):
    """Yangi va o'zgargan testlarni oladi. Server javob bermasa OSError."""
    with _lock, owned_by(user.pk):
        status, answer = remote.call("/accounts/api/tests/")
        if status != 200 or not isinstance(answer.get("tests"), list):
            raise OSError("Server ro'yxatni bermadi")
        known = {row.pk: row for row in ServerTest.objects.select_related("test")}
        own = set(WordNativeTest.objects.exclude(pk__in=[r.test_id for r in known.values() if r.test_id])
                  .values_list("created_at", flat=True))
        todo = []
        for item in answer["tests"]:
            row = known.get(item["id"])
            if row and (row.signature == item["signature"] or not row.test_id):
                continue
            if not row and parse_datetime(item["created"]) in own:
                continue
            todo.append((item, row))
        result = {"added": 0, "updated": 0, "failed": 0, "remaining": max(0, len(todo) - BATCH)}
        for item, row in todo[:BATCH]:
            status, data = remote.call(f"/accounts/api/tests/{item['id']}/", raw=True)
            try:
                if status != 200:
                    raise ValueError("Server testni bermadi")
                with transaction.atomic():
                    test = update(row.test, data) if row else restore_backup(BytesIO(data))
                    place(test, item, user)
                    ServerTest.objects.update_or_create(remote_id=item["id"], defaults={
                        "test": test, "signature": item["signature"]})
                result["updated" if row else "added"] += 1
            except (ValueError, KeyError):
                result["failed"] += 1
        return result


def place(test, item, user):
    title = item["monitoring"] or NO_MONITORING
    monitoring = (WordNativeMonitoring.objects.filter(title=title).order_by("-created_at").first()
                  or WordNativeMonitoring.objects.create(title=title, owner=user))
    WordNativeTest.objects.filter(pk=test.pk).update(
        owner=user, monitoring=monitoring, created_at=parse_datetime(item["created"]))


def update(test, data):
    """Serverda o'zgargan testni yangilaydi. Localhostda tekshirilgan varaqlar variantlari bilan joyida qoladi."""
    manifest, original, documents = read_backup(BytesIO(data))
    for field in TEST_FIELDS:
        setattr(test, field, manifest["test"][field])
    test.variant_count = len(manifest["variants"])
    replaced = [(test.original_file.storage, test.original_file.name)]
    test.original_file.save(manifest["original"]["name"], ContentFile(original), save=False)
    test.save()
    present = {variant.variant_number: variant for variant in test.variants.all()}
    for item in manifest["variants"]:
        variant = present.pop(item["variant_number"], None) or WordNativeVariant(native_test=test)
        for field in VARIANT_FIELDS:
            setattr(variant, field, item[field])
        if item["file"]:
            if variant.docx_file:
                replaced.append((variant.docx_file.storage, variant.docx_file.name))
            variant.docx_file.save(item["file"]["name"], ContentFile(documents[item["variant_number"]]), save=False)
        variant.save()
    for variant in present.values():
        if not variant.scan_results.exists():
            variant.delete()
    transaction.on_commit(lambda: [storage.delete(name) for storage, name in replaced if name])
    return test
