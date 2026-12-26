"""Yuklama sinovi: 4 kishi bir vaqtda PDF tayyorlatadi va varaq tekshiradi (sun'iy testlar, vaqtinchalik baza).
    python deploy/yuk_sinovi.py"""
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_sinovi  # noqa: E402,F401  (Django'ni vaqtinchalik baza bilan sozlaydi)

import fitz  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.db import close_old_connections  # noqa: E402
from django.test import Client  # noqa: E402

from exams.models import WordNativeTest  # noqa: E402
from exams.services.word_native_zip_builder import build_combined_questions_pdf_from_saved_variants as build  # noqa: E402


def create(variants):
    source = io.BytesIO(pdf_sinovi.bank())
    source.name = "sinov.docx"
    data = Client().post("/api/word-native/import/test-bank/", {
        "word_file": source, "title": "Sinov", "subject": "math", "variant_count": variants, "question_count": 30,
        "shuffle_questions": "true", "shuffle_options": "true", "include_answer_sheet": "true"}).json()
    test = WordNativeTest.objects.get(pk=data["id"])
    for variant in test.variants.all():
        variant.answer_key = {str(n): "A" for n in range(1, 31)}
        for row in variant.answer_rows:
            row["correct_answer"] = "A"
        variant.save()
    return test


def timed(name, work):
    started = time.time()
    try:
        note = work()
    except Exception as error:
        note = f"XATO {type(error).__name__}: {error}"
    finally:
        close_old_connections()
    return name, round(time.time() - started, 1), note


def check(test, sheets):
    files = []
    for index, data in enumerate(sheets):
        file = io.BytesIO(data)
        file.name = f"varaq{index}.jpg"
        files.append(file)
    answer = Client().post(f"/api/word-native/tests/{test.pk}/check/", {"scan_file": files})
    return f"{answer.status_code} {str(answer.content[:120], 'utf-8', 'ignore') if answer.status_code >= 400 else ''}"


def main():
    call_command("migrate", verbosity=0)
    first = create(10)
    document = fitz.open(stream=build(first), filetype="pdf")
    sheets = [document[p].get_pixmap(dpi=200).tobytes("jpeg") for p in range(2, len(document), 4)]
    print("varaqlar", len(sheets), timed("yolg'iz PDF, 10 variant", lambda: len(build(create(10)))),
          timed("yolg'iz tekshirish, 10 varaq", lambda: check(first, sheets)), flush=True)
    # Har safar yangi test: tayyor PDF keshdan olinmasin, konvertatsiya haqiqatan ishlasin.
    jobs = [("yangi test va PDF", lambda: len(build(create(10))))] * 2 + [("tekshirish", lambda: check(first, sheets[:5]))] * 2
    started = time.time()
    with ThreadPoolExecutor(5) as pool:
        running = [pool.submit(timed, *job) for job in jobs]
        delays = []
        while not all(r.done() for r in running):
            delays.append(timed("sahifa", lambda: Client().get("/api/word-native/monitorings/").status_code)[1])
            time.sleep(0.5)
        print("birga", [r.result() for r in running], "jami", round(time.time() - started, 1))
    print("shu paytda oddiy sahifa: eng ko'pi", max(delays), "soniya")
    peak = Path("/sys/fs/cgroup/memory.peak")
    print(json.dumps({"xotira_cho'qqisi_MB": int(peak.read_text()) >> 20 if peak.exists() else None}))


main()
