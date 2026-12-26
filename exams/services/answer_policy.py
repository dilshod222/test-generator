"""Answer-key policy. ALL is a teacher decision, never a student option."""
from exams.services.word_question_parser import normalize_answer

FULL_CREDIT = "ALL"
FULL_CREDIT_LABEL = "To‘g‘ri javob yo‘q (hammaga 1 ball)"
FULL_CREDIT_NOTE = "* — To‘g‘ri javob yo‘q: barcha o‘quvchilarga 1 ball, bo‘sh yoki ko‘p belgilangan javobga ham."


def normalize_key(value):
    if isinstance(value, str) and value.strip().upper() == FULL_CREDIT:
        return FULL_CREDIT
    return normalize_answer(value)


def is_full_credit(value):
    return normalize_key(value) == FULL_CREDIT


def answer_is_correct(student_answer, correct_answer):
    key = normalize_key(correct_answer)
    return bool(key) and (key == FULL_CREDIT or normalize_answer(student_answer) == key)


def key_label(value):
    return FULL_CREDIT_LABEL if is_full_credit(value) else value


def compact_key(value):
    return "*" if is_full_credit(value) else value
