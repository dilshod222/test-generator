from .models import MiniTest


def build_variants(title, questions, count, size, fmt):
    from exams.web_views.word_native import build_variant_docx, build_answer_keys_excel
    from exams.api_views.word_native_generation import build_test_bank_question_sets
    from exams.services.word_native_zip_builder import convert_docx_items_to_pdf_bytes

    groups = build_test_bank_question_sets(questions, count, size)
    files, mapping, rows = [], {}, []
    for number, group in enumerate(groups, 1):
        document, answer_rows = build_variant_docx(title, number, group, True, True, True)
        files.append({"key": f"variant_{number}", "docx_bytes": document.getvalue()})
        mapping[str(number)] = {str(row["question_number"]): {
            "source": str(row["source_row"] - 1), "answer": row["correct_answer"],
            "options": [option["original_label"] for option in row["options"]]
        } for row in answer_rows}
        rows.extend(answer_rows)
    if fmt not in ("docx", "pdf"):
        raise ValueError("Fayl turi noto‘g‘ri.")
    pdfs = convert_docx_items_to_pdf_bytes(files)[0] if fmt == "pdf" else {}
    if fmt == "pdf" and any(item["key"] not in pdfs for item in files):
        raise ValueError("PDF tayyorlanmadi. Word formatini tanlang.")
    documents = [(f"{item['key']}.{fmt}", pdfs[item["key"]] if fmt == "pdf" else item["docx_bytes"])
                 for item in files]
    keys = build_answer_keys_excel(title=title, all_answer_rows=rows).getvalue()
    return documents, mapping, keys


def get_mapping(owner, test_id):
    if str(test_id).startswith("site:"):
        from exams.models import WordNativeTest
        try:
            native = WordNativeTest.objects.get(pk=int(str(test_id)[5:]))
        except WordNativeTest.DoesNotExist:
            raise ValueError("Test topilmadi.") from None
        return {str(v.variant_number): {str(n): {"answer": a} for n, a in v.answer_key.items()}
                for v in native.variants.all()}
    try:
        return MiniTest.objects.get(pk=int(test_id), owner_id=owner).mapping
    except MiniTest.DoesNotExist:
        raise ValueError("Test topilmadi.") from None


def available_tests(owner):
    from exams.models import WordNativeTest
    local = [{"id": str(t.pk), "title": t.title, "monitoring": t.monitoring,
              "variants": list(t.mapping), "created": t.created_at.isoformat()}
             for t in MiniTest.objects.filter(owner_id=owner).order_by("-created_at")[:100]]
    site = [{"id": f"site:{t.pk}", "title": t.title,
             "monitoring": str(t.monitoring) if t.monitoring_id else "",
             "variants": [], "created": t.created_at.isoformat()}
            for t in WordNativeTest.objects.select_related("monitoring").order_by("-created_at")[:100]]
    return sorted(local + site, key=lambda t: t["created"], reverse=True)
