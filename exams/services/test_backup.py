"""Tiklash fayli (.testgen): bitta testning o'zi, savollar tartibi, variantlari va kalitlari.

Fayl ZIP arxiv. Variant DOCX'lari ichida rasmlar takrorlangani uchun ularning
bo'laklari alohida, bir martadan saqlanadi va tiklashda qayta yig'iladi.
"""
import hashlib
import json
import os
import re
import zipfile
from io import BytesIO

from django.core.files.base import ContentFile
from django.db import transaction

from exams.models import WordNativeTest, WordNativeVariant

EXTENSION = "testgen"
MANIFEST = "testgen.json"
MAX_UNPACKED = 700 * 1024 * 1024
TEST_FIELDS = ("title", "subject", "variant_count", "question_count", "shuffle_questions",
               "shuffle_options", "include_answer_sheet", "source_questions")
VARIANT_FIELDS = ("variant_number", "student_id_number", "student_full_name", "answer_key", "answer_rows")
BROKEN = "Tiklash fayli buzilgan yoki to‘liq emas. Faylni qaytadan oling."


def _read(field):
    if not field or not field.name:
        return None
    with field.open("rb") as source:
        return source.read()


def build_backup(test):
    output, stored = BytesIO(), set()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:

        def add(data):
            digest = hashlib.sha256(data).hexdigest()
            if digest not in stored:
                stored.add(digest)
                archive.writestr("parts/" + digest, data)
            return digest

        def pack(field):
            data = _read(field)
            if data is None:
                return None
            name = os.path.basename(field.name)
            if not name.lower().endswith(".docx"):
                return {"name": name, "part": add(data)}
            with zipfile.ZipFile(BytesIO(data)) as document:
                return {"name": name, "docx": [[item.filename, add(document.read(item))]
                                               for item in document.infolist() if not item.is_dir()]}

        manifest = {
            "format": EXTENSION, "version": 1,
            "created": test.created_at.isoformat(),
            "test": {field: getattr(test, field) for field in TEST_FIELDS},
            "original": pack(test.original_file),
            "variants": [{**{field: getattr(variant, field) for field in VARIANT_FIELDS},
                          "file": pack(variant.docx_file)} for variant in test.variants.all()],
        }
        archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False))
    return output.getvalue()


def is_backup(upload):
    upload.seek(0)
    try:
        with zipfile.ZipFile(upload) as archive:
            return MANIFEST in archive.namelist()
    except zipfile.BadZipFile:
        return False
    finally:
        upload.seek(0)


def _number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(BROKEN)
    return value


def _check(manifest):
    if manifest["format"] != EXTENSION:
        raise ValueError(BROKEN)
    if manifest["version"] != 1:
        raise ValueError("Bu tiklash fayli dasturning yangiroq versiyasida yaratilgan.")
    test, variants = manifest["test"], manifest["variants"]
    if not isinstance(test["title"], str) or not test["title"].strip() or not isinstance(test["source_questions"], dict):
        raise ValueError(BROKEN)
    if any(type(test[name]) is not bool for name in ("shuffle_questions", "shuffle_options", "include_answer_sheet")):
        raise ValueError(BROKEN)
    count = _number(test["question_count"], 1, 1000)
    if not isinstance(variants, list) or not 1 <= len(variants) <= 1000 or not manifest["original"]:
        raise ValueError(BROKEN)
    for variant in variants:
        _number(variant["variant_number"], 1, 10 ** 6)
        if variant["student_id_number"] is not None:
            _number(variant["student_id_number"], 0, 10 ** 6)
        key, rows = variant["answer_key"], variant["answer_rows"]
        if not isinstance(variant["student_full_name"], str) or not isinstance(key, dict) or not isinstance(rows, list):
            raise ValueError(BROKEN)
        if len(rows) != count or not all(isinstance(row, dict) for row in rows):
            raise ValueError(BROKEN)
        if not all(re.fullmatch(r"\d{1,4}", number) and isinstance(answer, str) for number, answer in key.items()):
            raise ValueError(BROKEN)
    if len({variant["variant_number"] for variant in variants}) != len(variants):
        raise ValueError(BROKEN)
    if test["subject"] not in dict(WordNativeTest.SUBJECT_CHOICES):
        test["subject"] = "other"


def read_backup(upload):
    """(ma'lumotlar, asl fayl, {variant raqami: DOCX}) qaytaradi. Bazaga tegmaydi."""
    try:
        with zipfile.ZipFile(upload) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED:
                raise ValueError("Tiklash fayli juda katta.")
            manifest = json.loads(archive.read(MANIFEST))
            _check(manifest)
            budget = [MAX_UNPACKED * 3]

            def part(digest):
                data = archive.read("parts/" + digest)
                budget[0] -= len(data)
                if budget[0] < 0:
                    raise ValueError("Tiklash fayli juda katta.")
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(BROKEN)
                return data

            def unpack(entry):
                if "part" in entry:
                    return part(entry["part"])
                output = BytesIO()
                with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as document:
                    for name, digest in entry["docx"]:
                        document.writestr(name, part(digest))
                return output.getvalue()

            for entry in (manifest["original"], *(item["file"] for item in manifest["variants"] if item["file"])):
                entry["name"] = os.path.basename(str(entry["name"]).replace("\\", "/"))[-80:]
                if not entry["name"].lower().endswith((".docx", ".doc", ".pdf", ".zip", ".rar")):
                    raise ValueError(BROKEN)
            return manifest, unpack(manifest["original"]), {
                item["variant_number"]: unpack(item["file"]) for item in manifest["variants"] if item["file"]}
    except (KeyError, TypeError, AttributeError, zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(BROKEN) from error


def restore_backup(upload):
    """Faylni joriy foydalanuvchining yangi testi qilib ochadi."""
    manifest, original, documents = read_backup(upload)
    saved = []

    def save(field, name, data):
        field.save(name, ContentFile(data), save=False)
        saved.append((field.storage, field.name))

    try:
        with transaction.atomic():
            fields = {name: manifest["test"][name] for name in TEST_FIELDS}
            fields.update(title=fields["title"][:255], variant_count=len(manifest["variants"]))
            test = WordNativeTest(**fields)
            save(test.original_file, manifest["original"]["name"], original)
            test.save()
            for item in manifest["variants"]:
                values = {name: item[name] for name in VARIANT_FIELDS}
                values["student_full_name"] = values["student_full_name"][:255]
                variant = WordNativeVariant(native_test=test, **values)
                if item["file"]:
                    save(variant.docx_file, item["file"]["name"], documents[item["variant_number"]])
                variant.save()
        return test
    except Exception:
        for storage, name in saved:
            storage.delete(name)
        raise
