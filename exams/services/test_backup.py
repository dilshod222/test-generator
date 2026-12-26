"""Tiklash fayli (.testgen): bitta testning o'zi, savollar tartibi, variantlari va kalitlari.

Fayl ZIP arxiv. Variant DOCX'larining bo'laklari bir martadan saqlanadi va hammasi
birga siqiladi: variantlar bir-biriga o'xshagani uchun ulardan asosan savollar tartibi qoladi.
Titul varaq saqlanmaydi, tiklashda variant raqamidan qayta chiziladi (2-versiya).
1-versiyadagi eski fayllar ham ochiladi.
"""
import hashlib
import json
import lzma
import os
import re
import zipfile
from io import BytesIO
from types import SimpleNamespace

from django.core.files.base import ContentFile
from django.db import transaction

from exams.models import WordNativeTest, WordNativeVariant

EXTENSION = "testgen"
MANIFEST = "testgen.json"
PARTS = "parts.bin"
SHEET = "titul"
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


def _sheet(number, question_count, id_number, name):
    from exams.views import build_answer_sheet_image
    return build_answer_sheet_image(SimpleNamespace(variant_number=number), question_count,
                                    id_number=id_number, student_full_name=name).getvalue()


def _stored_sheet(data):
    """DOCX oxiridagi titul varaq rasmi. Oddiy savol rasmi hech qachon titul deb olinmaydi."""
    from exams.services.word_native_pdf_export import questions_only_docx
    from exams.services.word_native_zip_builder import extract_last_embedded_image_from_docx_bytes
    try:
        return extract_last_embedded_image_from_docx_bytes(data) if questions_only_docx(data) != data else None
    except (KeyError, ValueError, zipfile.BadZipFile):
        return None


def _same_picture(first, second):
    if first == second:
        return True
    import fitz
    a, b = fitz.Pixmap(first), fitz.Pixmap(second)
    if (a.width, a.height, a.n) != (b.width, b.height, b.n):
        return False
    a, b = a.samples[::7], b.samples[::7]
    return sum(x != y for x, y in zip(a, b)) < len(a) * 0.003  # shrift farqi mumkin, joylashuv farqi emas


def _sheets_can_be_redrawn(test, variants):
    """Eski ko'rinishdagi titullar hozirgidan farq qiladi: ular faylda rasm bo'lib qoladi."""
    named = [variant for variant in variants if variant.student_full_name][:1]
    for variant in {v.pk: v for v in (*variants[:1], *named, *variants[-1:])}.values():
        old = _stored_sheet(_read(variant.docx_file))
        if old and not _same_picture(old, _sheet(variant.variant_number, test.question_count,
                                                 variant.student_id_number, variant.student_full_name)):
            return False
    return True


def build_backup(test):
    output, stored = BytesIO(), {}
    variants = list(test.variants.all())
    redraw = _sheets_can_be_redrawn(test, variants)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_LZMA) as archive:

        def add(data):
            digest = hashlib.sha256(data).hexdigest()
            stored.setdefault(digest, data)
            return digest

        def pack(field, sheet=False):
            data = _read(field)
            if data is None:
                return None
            name = os.path.basename(field.name)
            if not name.lower().endswith(".docx"):
                return {"name": name, "part": add(data)}
            picture = _stored_sheet(data) if sheet and redraw else None
            with zipfile.ZipFile(BytesIO(data)) as document:
                files = [(item.filename, document.read(item)) for item in document.infolist() if not item.is_dir()]
            return {"name": name, "docx": [
                [path, SHEET if picture and content == picture else add(content)] for path, content in files]}

        manifest = {
            "format": EXTENSION, "version": 2,
            "created": test.created_at.isoformat(),
            "test": {field: getattr(test, field) for field in TEST_FIELDS},
            "original": pack(test.original_file),
            "variants": [{**{field: getattr(variant, field) for field in VARIANT_FIELDS},
                          "file": pack(variant.docx_file, sheet=True)} for variant in variants],
        }
        # O'xshash bo'laklar yonma-yon turganda birga yaxshi siqiladi, rasmlar oxirida.
        order = sorted(stored, key=lambda digest: stored[digest][:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0"))
        manifest["parts"] = [[digest, len(stored[digest])] for digest in order]
        archive.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, separators=(",", ":")))
        archive.writestr(PARTS, b"".join(stored[digest] for digest in order))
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
    if manifest["version"] not in (1, 2):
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
            places, start = {}, 0
            if manifest["version"] == 2:
                packed = memoryview(archive.read(PARTS))
                for digest, size in manifest["parts"]:
                    places[digest] = (start, start + _number(size, 0, MAX_UNPACKED))
                    start += size

            def part(digest):
                data = (bytes(packed[slice(*places[digest])]) if manifest["version"] == 2
                        else archive.read("parts/" + digest))
                budget[0] -= len(data)
                if budget[0] < 0:
                    raise ValueError("Tiklash fayli juda katta.")
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError(BROKEN)
                return data

            def unpack(entry, variant=None):
                if "part" in entry:
                    return part(entry["part"])
                output = BytesIO()
                with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as document:
                    for name, digest in entry["docx"]:
                        document.writestr(name, _sheet(
                            variant["variant_number"], manifest["test"]["question_count"], variant["student_id_number"],
                            variant["student_full_name"]) if variant and digest == SHEET else part(digest))
                return output.getvalue()

            for entry in (manifest["original"], *(item["file"] for item in manifest["variants"] if item["file"])):
                entry["name"] = os.path.basename(str(entry["name"]).replace("\\", "/"))[-80:]
                if not entry["name"].lower().endswith((".docx", ".doc", ".pdf", ".zip", ".rar")):
                    raise ValueError(BROKEN)
            return manifest, unpack(manifest["original"]), {
                item["variant_number"]: unpack(item["file"], item) for item in manifest["variants"] if item["file"]}
    except (KeyError, TypeError, AttributeError, zipfile.BadZipFile, lzma.LZMAError,
            EOFError, UnicodeDecodeError, json.JSONDecodeError) as error:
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
