from rest_framework import serializers
from exams.services.answer_policy import is_full_credit, answer_is_correct

from exams.models import (
    WordNativeTest,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)


def normalize_answer_value(value):
    if value is None:
        return "-"

    if isinstance(value, list):
        if not value:
            return "-"

        return ", ".join(str(item) for item in value)

    value = str(value).strip()

    if not value:
        return "-"

    return value


def join_numbers(values):
    if not values:
        return "-"

    return ", ".join(str(value) for value in values)


def build_question_details(result):
    details = []

    total_questions = result.total_questions or 0
    raw_detected_answers = result.detected_answers or {}
    manual_corrections = result.manual_answer_corrections or {}
    detected_answers = dict(raw_detected_answers)
    detected_answers.update(manual_corrections)

    answer_key = {}

    if result.variant and result.variant.answer_key:
        answer_key = result.variant.answer_key or {}

    blank_questions = set(result.blank_questions or [])
    multiple_questions = set(result.multiple_questions or [])
    wrong_questions = set(result.wrong_questions or [])

    for question_number in range(1, total_questions + 1):
        question_key = str(question_number)

        student_answer = normalize_answer_value(
            detected_answers.get(question_key, "BLANK")
        )

        correct_answer = normalize_answer_value(
            answer_key.get(question_key, "-")
        )

        if is_full_credit(correct_answer):
            status = "correct"
            status_label = "Hammaga 1 ball"
        elif question_number in multiple_questions or student_answer == "MULTIPLE":
            status = "multiple"
            status_label = "2 ta javob"
        elif question_number in blank_questions or student_answer == "BLANK":
            status = "blank"
            status_label = "Bo'sh"
        elif question_number in wrong_questions:
            status = "wrong"
            status_label = "Noto'g'ri"
        elif answer_is_correct(student_answer, correct_answer):
            status = "correct"
            status_label = "To'g'ri"
        else:
            status = "wrong"
            status_label = "Noto'g'ri"

        details.append(
            {
                "question_number": question_number,
                "student_answer": student_answer,
                "correct_answer": correct_answer,
                "status": status,
                "status_label": status_label,
                "manually_corrected": question_key in manual_corrections,
                "detected_answer": normalize_answer_value(raw_detected_answers.get(question_key, "BLANK")),
            }
        )

    return details


def build_result_summary(result):
    question_details = build_question_details(result)

    correct_questions = [
        item["question_number"]
        for item in question_details
        if item["status"] == "correct"
    ]

    wrong_questions_all = [
        item["question_number"]
        for item in question_details
        if item["status"] in ["wrong", "blank", "multiple"]
    ]

    detected_summary = [
        {
            "question_number": item["question_number"],
            "answer": item["student_answer"],
            "is_correct": item["status"] == "correct",
        }
        for item in question_details
    ]

    answer_key_summary = [
        {
            "question_number": item["question_number"],
            "answer": item["correct_answer"],
        }
        for item in question_details
    ]

    invalid_questions = sorted(
        set(
            list(result.blank_questions or [])
            + list(result.multiple_questions or [])
        )
    )

    return {
        "question_details": question_details,
        "detected_summary": detected_summary,
        "answer_key_summary": answer_key_summary,
        "correct_questions": correct_questions,
        "wrong_questions_all": wrong_questions_all,
        "correct_questions_text": join_numbers(correct_questions),
        "wrong_questions_all_text": join_numbers(wrong_questions_all),
        "blank_questions_text": join_numbers(result.blank_questions or []),
        "multiple_questions_text": join_numbers(result.multiple_questions or []),
        "invalid_questions": invalid_questions,
        "invalid_count": len(invalid_questions),
    }


class WordNativeTestSerializer(serializers.ModelSerializer):
    variants_count = serializers.SerializerMethodField()
    answers_ready = serializers.SerializerMethodField()
    requires_answer_source = serializers.SerializerMethodField()
    monitoring_title = serializers.SerializerMethodField()

    def get_answers_ready(self, obj):
        from exams.services.word_answer_keys import test_key_ready
        return test_key_ready(obj)

    def get_requires_answer_source(self, obj):
        return any(
            str(item.get("file", "")).startswith("Variant ")
            for item in (obj.source_questions or {}).values()
        )

    def get_monitoring_title(self, obj):
        return obj.monitoring.title if obj.monitoring_id else ""

    class Meta:
        model = WordNativeTest
        fields = "__all__"
        read_only_fields = [
            "id",
            "owner",
            "question_count",
            "created_at",
            "updated_at",
        ]

    def get_variants_count(self, obj):
        return obj.variants.count()


class WordNativeVariantSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = WordNativeVariant
        fields = "__all__"

    def get_download_url(self, obj):
        request = self.context.get("request")
        path = f"/api/word-native/variants/{obj.id}/download/"

        if request:
            return request.build_absolute_uri(path)

        return path


class WordNativeScanResultSerializer(serializers.ModelSerializer):
    variant_number = serializers.SerializerMethodField()
    question_details = serializers.SerializerMethodField()
    detected_summary = serializers.SerializerMethodField()
    answer_key_summary = serializers.SerializerMethodField()
    correct_questions = serializers.SerializerMethodField()
    wrong_questions_all = serializers.SerializerMethodField()
    correct_questions_text = serializers.SerializerMethodField()
    wrong_questions_all_text = serializers.SerializerMethodField()
    blank_questions_text = serializers.SerializerMethodField()
    multiple_questions_text = serializers.SerializerMethodField()
    invalid_questions = serializers.SerializerMethodField()
    invalid_count = serializers.SerializerMethodField()

    class Meta:
        model = WordNativeScanResult
        fields = "__all__"

    def get_variant_number(self, obj):
        if obj.detected_variant_number:
            return obj.detected_variant_number

        if obj.variant:
            return obj.variant.variant_number

        return None

    def get_summary(self, obj):
        if not hasattr(obj, "_api_result_summary"):
            obj._api_result_summary = build_result_summary(obj)

        return obj._api_result_summary

    def get_question_details(self, obj):
        return self.get_summary(obj)["question_details"]

    def get_detected_summary(self, obj):
        return self.get_summary(obj)["detected_summary"]

    def get_answer_key_summary(self, obj):
        return self.get_summary(obj)["answer_key_summary"]

    def get_correct_questions(self, obj):
        return self.get_summary(obj)["correct_questions"]

    def get_wrong_questions_all(self, obj):
        return self.get_summary(obj)["wrong_questions_all"]

    def get_correct_questions_text(self, obj):
        return self.get_summary(obj)["correct_questions_text"]

    def get_wrong_questions_all_text(self, obj):
        return self.get_summary(obj)["wrong_questions_all_text"]

    def get_blank_questions_text(self, obj):
        return self.get_summary(obj)["blank_questions_text"]

    def get_multiple_questions_text(self, obj):
        return self.get_summary(obj)["multiple_questions_text"]

    def get_invalid_questions(self, obj):
        return self.get_summary(obj)["invalid_questions"]

    def get_invalid_count(self, obj):
        return self.get_summary(obj)["invalid_count"]


class WordNativeScanSessionSerializer(serializers.ModelSerializer):
    results = WordNativeScanResultSerializer(many=True, read_only=True)
    test_title = serializers.SerializerMethodField()

    class Meta:
        model = WordNativeScanSession
        fields = "__all__"

    def get_test_title(self, obj):
        if obj.native_test:
            return obj.native_test.title

        return ""
