"""Persist original question identities and translate keys through saved permutations."""
from copy import deepcopy

from exams.services.word_question_parser import parse_questions
from exams.services.answer_policy import normalize_key, is_full_credit, FULL_CREDIT

PENDING_MESSAGE = "Avval 'Javoblarni kiritish' sahifasida barcha javoblarni saqlang."


def variant_key_ready(variant):
    rows = variant.answer_rows or []
    count = len(rows) or variant.native_test.question_count
    key = variant.answer_key or {}
    return bool(count and all(normalize_key(key.get(str(i))) for i in range(1, count + 1)))


def test_key_ready(test):
    variants = list(test.variants.all())
    return bool(variants) and all(variant_key_ready(v) for v in variants)


def prepare_questions(test, questions):
    catalog = deepcopy(test.source_questions or {})
    for question in questions:
        key = question.get("source_id", str(question["source_row"]))
        old = catalog.get(key, {})
        answer = old.get("answer", question["correct_original_label"])
        question["correct_original_label"] = answer
        catalog[key] = {
            "number": question.get("source_number", str(question["source_row"] - 1)),
            "file": question.get("source_file", ""),
            "text": question["question_cell"].text[:600],
            "answer": answer,
        }
    test.source_questions = catalog
    test.save(update_fields=["source_questions", "updated_at"])


def original_catalog(test):
    if test.source_questions:
        return deepcopy(test.source_questions)
    # Compatibility with variants generated before this update.
    catalog = {}
    try:
        for question in parse_questions(test.original_file.path):
            catalog[question["source_id"]] = {
                "number": question["source_number"], "file": "",
                "text": question["question_cell"].text[:600],
                "answer": question["correct_original_label"],
            }
    except (OSError, ValueError):
        pass
    for variant in test.variants.all():
        for row in variant.answer_rows or []:
            key = str(row.get("source_id", row.get("source_row", "")))
            if not key:
                raise ValueError("Eski variantda original savol bog'lanishi topilmadi. Testni qayta yarating.")
            correct = normalize_key(row.get("correct_answer"))
            answer = next((o.get("original_label", "") for o in row.get("options", [])
                           if o.get("label") == correct), "") if correct else ""
            if is_full_credit(correct):
                answer = FULL_CREDIT
            item = catalog.setdefault(key, {"number": row.get("source_number", key),
                                           "file": row.get("source_file", ""),
                                           "text": row.get("question_content", {}).get("text", ""), "answer": answer})
            if answer and item["answer"] and item["answer"] != answer:
                raise ValueError("Eski bazalardagi savol bog'lanishi bir xil. Bu testni yangi versiyada qayta yarating.")
            if answer:
                item["answer"] = answer
    return catalog


def remap_rows(rows, catalog):
    updated = deepcopy(rows)
    answer_key = {}
    for row in updated:
        source_id = str(row.get("source_id", row.get("source_row", "")))
        if source_id not in catalog:
            raise ValueError("Variant va original savol bog'lanishi topilmadi.")
        original = catalog[source_id]["answer"]
        options = row.get("options", [])
        mapping = {o.get("original_label"): o.get("label") for o in options}
        if set(mapping) != set("ABCD") or set(mapping.values()) != set("ABCD"):
            raise ValueError("Variant javoblarining almashish tartibi saqlanmagan. Testni qayta yarating.")
        row["correct_answer"] = FULL_CREDIT if is_full_credit(original) else (mapping[original] if original else "")
        answer_key[str(row["question_number"])] = row["correct_answer"]
    return updated, answer_key
