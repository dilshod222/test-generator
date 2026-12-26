"""Serverda PDF to'g'ri chiqishini tekshiradi: 30 ta formulali savoldan variantlar tuzadi, har variant necha bet
bo'lganini va qancha vaqt ketganini yozadi. Haqiqiy testlar ishlatilmaydi, baza vaqtinchalik.
    python deploy/pdf_sinovi.py natija_papkasi"""
import io
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["TEST_GENERATOR_RUNTIME_DIR"] = os.getenv("SINOV_PAPKA") or tempfile.mkdtemp()
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
import django  # noqa: E402
django.setup()

import fitz  # noqa: E402
from django.core.management import call_command  # noqa: E402
from django.test import Client  # noqa: E402
from docx import Document  # noqa: E402
from docx.oxml import parse_xml  # noqa: E402

M = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
r = lambda t: f'<m:r><m:t xml:space="preserve">{t}</m:t></m:r>'
frac = lambda a, b: f"<m:f><m:num>{a}</m:num><m:den>{b}</m:den></m:f>"
HIDE = '<m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/>'
root = lambda a, n="": f"<m:rad>{f'<m:deg>{r(n)}</m:deg>' if n else HIDE}<m:e>{a}</m:e></m:rad>"
power = lambda a, b: f"<m:sSup><m:e>{a}</m:e><m:sup>{b}</m:sup></m:sSup>"
index = lambda a, b: f"<m:sSub><m:e>{a}</m:e><m:sub>{b}</m:sub></m:sSub>"
par = lambda a: f"<m:d><m:e>{a}</m:e></m:d>"
integral = lambda a, b, c: (f'<m:nary><m:naryPr><m:chr m:val="∫"/></m:naryPr><m:sub>{a}</m:sub><m:sup>{b}</m:sup>'
                            f"<m:e>{c}</m:e></m:nary>")

SHAPES = [
    lambda i: ["Hisoblang: ", frac(r(f"{i}+3"), r("4")) + r("−") + frac(r("2"), r(f"{i + 5}"))],
    lambda i: ["Tenglamaning ildizlari yig‘indisini toping: ", power(r("x"), r("2")) + r(f"−{i + 2}x+{i}=0")],
    lambda i: ["Ifodani soddalashtiring: ", root(r(f"{i * i + 1}")) + r("·") + root(power(r("a"), r("5")), "3")],
    lambda i: [f"To‘g‘ri burchakli uchburchakning katetlari {i} sm va {i + 7} sm. Uning gipotenuzasiga tushirilgan "
               "balandligini va unga ichki chizilgan aylana radiusini toping."],
    lambda i: ["Agar ", index(r("log"), r("2")) + r(f"x={i}"), " bo‘lsa, ", frac(power(r("x"), r("2")), root(r("x"))),
               " ning qiymatini toping."],
    lambda i: ["Integralni hisoblang: ", integral(r("0"), r(f"{i}"), par(power(r("x"), r("2")) + r("+1")) + r("dx"))],
]


def fill(paragraph, parts):
    for part in parts:
        if part.startswith("<m:"):
            paragraph._p.append(parse_xml(f"<m:oMath {M}>{part}</m:oMath>"))
        else:
            paragraph.add_run(part)


def bank():
    document = Document()
    for i in range(1, 31):
        paragraph = document.add_paragraph(f"{i}. ")
        fill(paragraph, SHAPES[i % len(SHAPES)](i))
        for n, label in enumerate("ABCD"):
            option = document.add_paragraph(f"{label}) ")
            fill(option, [frac(r(f"{i + n}"), r(f"{n + 2}"))] if i % 3 == 0 else [root(r(f"{i + n}"))] if i % 3 == 1
                 else [f"{i * 3 + n}"])
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    call_command("migrate", verbosity=0)
    source = io.BytesIO(bank())
    source.name = "sinov.docx"
    started = time.time()
    answer = Client().post("/api/word-native/import/test-bank/", {
        "word_file": source, "title": "Sinov", "subject": "math", "variant_count": 3, "question_count": 30,
        "shuffle_questions": "true", "shuffle_options": "true", "include_answer_sheet": "true"})
    data = answer.json()
    assert answer.status_code == 201, data
    from exams.models import WordNativeTest
    from exams.services.word_native_zip_builder import build_combined_questions_pdf_from_saved_variants
    created = time.time()
    pdf = build_combined_questions_pdf_from_saved_variants(WordNativeTest.objects.get(pk=data["id"]))
    pdf_ready = time.time()
    from exams.api_views.word_native_online import build_question_detail
    variant = WordNativeTest.objects.get(pk=data["id"]).variants.first()
    import base64
    for number in (1, 6, 10):
        question = build_question_detail(variant.native_test, variant, number)
        for name, content in [("savol", question["content"])] + [(o["label"], o["content"]) for o in question["options"]]:
            for image in content["images"]:
                (out / f"online_{number}_{name}.png").write_bytes(base64.b64decode(image["data_url"].split(",")[1]))
    online = round((time.time() - pdf_ready) / 3, 1)
    document = fitz.open(stream=pdf, filetype="pdf")
    text = [page.get_text() for page in document]
    result = {"tizim": f"{platform.system()} {platform.machine()}", "bet": len(document), "variant": 3,
              "bir_variantga": len(document) / 3, "test_soniya": round(created - started, 1),
              "pdf_soniya": round(pdf_ready - created, 1),
              "online_savol_soniya": online, "shriftlar": sorted({f[3] for p in document for f in p.get_fonts()}),
              "matn_uzunligi": [len(t) for t in text]}
    (out / "natija.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "savollar.pdf").write_bytes(pdf)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
