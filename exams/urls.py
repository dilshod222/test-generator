from django.urls import path
from django.views.generic import RedirectView

from . import views
from exams.web_views import word_native as word_native_views

urlpatterns = [
    # =========================================================
    # ASOSIY DASHBOARD — ESKI HOME SAHIFA
    # =========================================================

    path(
        "dashboard/",
        views.home,
        name="home",
    ),

    # =========================================================
    # QUESTION SET — ESKI TEST BANK SAHIFALARI
    # =========================================================

    path(
        "dashboard/question-sets/",
        views.question_set_list,
        name="question_set_list",
    ),
    path(
        "dashboard/question-sets/create/",
        views.question_set_create,
        name="question_set_create",
    ),
    path(
        "dashboard/question-sets/import-word/",
        views.question_set_import_word,
        name="question_set_import_word",
    ),
    path(
        "dashboard/question-sets/import-word-native/",
        word_native_views.word_native_random_import_view,
        name="question_set_import_word_native",
    ),
    path(
        "dashboard/question-sets/<int:question_set_id>/",
        views.question_set_detail,
        name="question_set_detail",
    ),
    path(
        "dashboard/question-sets/<int:question_set_id>/edit/",
        views.question_set_edit,
        name="question_set_edit",
    ),
    path(
        "dashboard/question-sets/<int:question_set_id>/delete/",
        views.question_set_delete,
        name="question_set_delete",
    ),

    # Bu eski question_list.html ichidagi {% url 'question_create' %} xatosiz ishlashi uchun
    path(
        "dashboard/questions/create/",
        RedirectView.as_view(pattern_name="question_set_list", permanent=False),
        name="question_create",
    ),
    path(
        "dashboard/question-sets/<int:question_set_id>/questions/create/",
        views.question_create,
        name="question_create",
    ),
    path(
        "dashboard/questions/<int:question_id>/edit/",
        views.question_edit,
        name="question_edit",
    ),
    path(
        "dashboard/questions/<int:question_id>/delete/",
        views.question_delete,
        name="question_delete",
    ),

    path(
        "dashboard/question-sets/<int:question_set_id>/generate/",
        views.generate_from_question_set,
        name="generate_from_question_set",
    ),

    # =========================================================
    # GENERATED TEST — ESKI RANDOM VARIANTLAR
    # =========================================================

    path(
        "dashboard/generated-tests/",
        views.generated_test_list,
        name="generated_test_list",
    ),
    path(
        "dashboard/generated-tests/<int:generated_test_id>/",
        views.generated_test_detail,
        name="generated_test_detail",
    ),
    path(
        "dashboard/generated-tests/<int:generated_test_id>/edit/",
        views.generated_test_edit,
        name="generated_test_edit",
    ),
    path(
        "dashboard/generated-tests/<int:generated_test_id>/delete/",
        views.generated_test_delete,
        name="generated_test_delete",
    ),

    # Siz bergan views.py ichida scan_answer_sheet va scan_report_download yo‘q.
    # Shuning uchun URL mavjud bo‘lsin, lekin vaqtincha detail sahifaga tushsin.
    path(
        "dashboard/generated-tests/<int:generated_test_id>/scan/",
        views.generated_test_detail,
        name="scan_answer_sheet",
    ),
    path(
        "dashboard/generated-tests/<int:generated_test_id>/scan/report/",
        views.generated_test_detail,
        name="scan_report_download",
    ),

    path(
        "dashboard/generated-variants/<int:variant_id>/pdf/",
        views.variant_pdf_download,
        name="variant_pdf_download",
    ),
    path(
        "dashboard/generated-variants/<int:variant_id>/docx/",
        views.variant_docx_download,
        name="variant_docx_download",
    ),

    # =========================================================
    # ALOHIDA TITUL / JAVOBLAR VARAQASI
    # =========================================================

    path(
        "dashboard/answer-sheet/create/",
        views.answer_sheet_create,
        name="answer_sheet_create",
    ),

    # =========================================================
    # WORD NATIVE TEST GENERATOR — ESKI ISHLAB TURGAN ENGINE
    # =========================================================

    path(
        "dashboard/native-tests/",
        word_native_views.word_native_test_list_view,
        name="word_native_test_list",
    ),
    path(
        "dashboard/native-tests/new/",
        word_native_views.word_native_random_import_view,
        name="word_native_random_import",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/",
        word_native_views.word_native_test_detail_view,
        name="word_native_test_detail",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/edit/",
        word_native_views.word_native_test_edit_view,
        name="word_native_test_edit",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/delete/",
        word_native_views.word_native_test_delete_view,
        name="word_native_test_delete",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/zip/",
        word_native_views.word_native_zip_download_view,
        name="word_native_zip_download",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/check/",
        word_native_views.word_native_check_upload_view,
        name="word_native_check",
    ),
    path(
        "dashboard/native-tests/<int:native_test_id>/check/",
        word_native_views.word_native_check_upload_view,
        name="word_native_check_upload",
    ),
    path(
        "dashboard/native-tests/variants/<int:variant_id>/download/",
        word_native_views.word_native_variant_download_view,
        name="word_native_variant_download",
    ),
    path(
        "dashboard/native-tests/check-sessions/<int:session_id>/",
        word_native_views.word_native_scan_result_view,
        name="word_native_scan_result",
    ),
    path(
        "dashboard/native-tests/check-sessions/<int:session_id>/docx/",
        word_native_views.word_native_scan_docx_download_view,
        name="word_native_scan_docx_download",
    ),
    path(
        "dashboard/native-tests/check-sessions/<int:session_id>/excel/",
        word_native_views.word_native_scan_excel_download_view,
        name="word_native_scan_excel_download",
    ),

    # =========================================================
    # ESKI /word-native/... URLLAR HAM BUZILMASIN
    # =========================================================

    path(
        "word-native/",
        word_native_views.word_native_test_list_view,
    ),
    path(
        "word-native/new/",
        word_native_views.word_native_random_import_view,
    ),
    path(
        "word-native/<int:native_test_id>/",
        word_native_views.word_native_test_detail_view,
    ),
    path(
        "word-native/<int:native_test_id>/edit/",
        word_native_views.word_native_test_edit_view,
    ),
    path(
        "word-native/<int:native_test_id>/delete/",
        word_native_views.word_native_test_delete_view,
    ),
    path(
        "word-native/<int:native_test_id>/zip/",
        word_native_views.word_native_zip_download_view,
    ),
    path(
        "word-native/<int:native_test_id>/check/",
        word_native_views.word_native_check_upload_view,
    ),
    path(
        "word-native/variants/<int:variant_id>/download/",
        word_native_views.word_native_variant_download_view,
    ),
    path(
        "word-native/check-sessions/<int:session_id>/",
        word_native_views.word_native_scan_result_view,
    ),
    path(
        "word-native/check-sessions/<int:session_id>/docx/",
        word_native_views.word_native_scan_docx_download_view,
    ),
    path(
        "word-native/check-sessions/<int:session_id>/excel/",
        word_native_views.word_native_scan_excel_download_view,
    ),
]