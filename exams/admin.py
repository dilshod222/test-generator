from django.contrib import admin

from exams.models import (
    QuestionSet,
    Question,
    GeneratedTest,
    TestVariant,
    VariantQuestion,
    WordNativeTest,
    WordNativeVariant,
    WordNativeScanSession,
    WordNativeScanResult,
)


@admin.register(QuestionSet)
class QuestionSetAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "subject",
        "grade",
        "created_at",
    )

    list_filter = (
        "subject",
        "grade",
        "created_at",
    )

    search_fields = (
        "title",
    )


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "question_set",
        "subject",
        "grade",
        "correct_answer",
        "created_at",
    )

    list_filter = (
        "subject",
        "grade",
        "correct_answer",
        "created_at",
    )

    search_fields = (
        "text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "question_set__title",
    )


class VariantQuestionInline(admin.TabularInline):
    model = VariantQuestion
    extra = 0

    fields = (
        "order",
        "correct_answer",
        "text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
    )


@admin.register(GeneratedTest)
class GeneratedTestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "question_set",
        "subject",
        "grade",
        "question_count",
        "variant_count",
        "shuffle_options",
        "created_at",
    )

    list_filter = (
        "subject",
        "grade",
        "shuffle_options",
        "created_at",
    )

    search_fields = (
        "title",
        "question_set__title",
    )


@admin.register(TestVariant)
class TestVariantAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "generated_test",
        "variant_number",
        "created_at",
    )

    list_filter = (
        "generated_test",
        "created_at",
    )

    search_fields = (
        "generated_test__title",
    )

    inlines = [
        VariantQuestionInline,
    ]


@admin.register(VariantQuestion)
class VariantQuestionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "variant",
        "order",
        "correct_answer",
    )

    list_filter = (
        "variant",
        "correct_answer",
    )

    search_fields = (
        "text",
        "option_a",
        "option_b",
        "option_c",
        "option_d",
        "variant__generated_test__title",
    )


class WordNativeVariantInline(admin.TabularInline):
    model = WordNativeVariant
    extra = 0

    readonly_fields = (
        "variant_number",
        "docx_file",
        "answer_key",
        "answer_rows",
        "created_at",
    )

    fields = (
        "variant_number",
        "docx_file",
        "answer_key",
        "answer_rows",
        "created_at",
    )


@admin.register(WordNativeTest)
class WordNativeTestAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "title",
        "subject",
        "question_count",
        "variant_count",
        "shuffle_questions",
        "shuffle_options",
        "include_answer_sheet",
        "created_at",
    )

    list_filter = (
        "subject",
        "shuffle_questions",
        "shuffle_options",
        "include_answer_sheet",
        "created_at",
    )

    search_fields = (
        "title",
    )

    inlines = [
        WordNativeVariantInline,
    ]


@admin.register(WordNativeVariant)
class WordNativeVariantAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "native_test",
        "variant_number",
        "docx_file",
        "created_at",
    )

    list_filter = (
        "native_test",
        "created_at",
    )

    search_fields = (
        "native_test__title",
    )

    readonly_fields = (
        "answer_key",
        "answer_rows",
    )


class WordNativeScanResultInline(admin.TabularInline):
    model = WordNativeScanResult
    extra = 0

    readonly_fields = (
        "file_name",
        "detected_variant_number",
        "correct_count",
        "wrong_count",
        "blank_count",
        "multiple_count",
        "score_percent",
        "status",
        "created_at",
    )

    fields = (
        "file_name",
        "variant",
        "detected_variant_number",
        "correct_count",
        "wrong_count",
        "blank_count",
        "multiple_count",
        "score_percent",
        "status",
        "created_at",
    )


@admin.register(WordNativeScanSession)
class WordNativeScanSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "native_test",
        "created_at",
    )

    list_filter = (
        "native_test",
        "created_at",
    )

    search_fields = (
        "native_test__title",
    )

    inlines = [
        WordNativeScanResultInline,
    ]


@admin.register(WordNativeScanResult)
class WordNativeScanResultAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "session",
        "file_name",
        "variant",
        "detected_variant_number",
        "correct_count",
        "total_questions",
        "score_percent",
        "status",
    )

    list_filter = (
        "status",
        "variant",
        "created_at",
    )

    search_fields = (
        "file_name",
        "session__native_test__title",
    )
