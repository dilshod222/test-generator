from django.contrib import admin
from .models import Question, GeneratedTest, TestVariant, VariantQuestion


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('id', 'subject', 'grade', 'topic', 'correct_answer', 'created_at')
    list_filter = ('subject', 'grade', 'correct_answer')
    search_fields = ('text', 'topic')


class VariantQuestionInline(admin.TabularInline):
    model = VariantQuestion
    extra = 0


@admin.register(TestVariant)
class TestVariantAdmin(admin.ModelAdmin):
    list_display = ('id', 'generated_test', 'variant_number')
    inlines = [VariantQuestionInline]


@admin.register(GeneratedTest)
class GeneratedTestAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'subject', 'grade', 'question_count', 'variant_count', 'created_at')


@admin.register(VariantQuestion)
class VariantQuestionAdmin(admin.ModelAdmin):
    list_display = ('id', 'test_variant', 'order', 'correct_answer')
    list_filter = ('correct_answer',)