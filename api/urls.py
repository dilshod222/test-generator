import re
from importlib import import_module

from django.urls import path

from telegram_app.storage import with_files

from . import views

generation_views = import_module("exams.api_views.word_native_generation")
online_views = import_module("exams.api_views.word_native_online")
from exams.api_views.answer_sheet import answer_sheet_create_api

from exams.api_views.word_answer_key import word_native_answer_excel_upload_api, word_native_answer_key_api
from exams.api_views.word_native_portable import (
    word_native_answer_source_upload_api,
    word_native_backup_download_api,
    word_native_restore_combined_word_api,
    word_native_scan_answer_correction_api,
)

urlpatterns = [
    path("word-native/scan-results/<int:result_id>/name/", views.word_native_scan_name_api, name="api_word_native_scan_name"),

    path("word-native/tests/<int:test_id>/answer-key/", word_native_answer_key_api, name="api_word_native_answer_key"),
    path("word-native/tests/<int:test_id>/answer-key/excel/", word_native_answer_excel_upload_api, name="api_word_native_answer_excel_upload"),
    path("word-native/tests/<int:test_id>/backup/", word_native_backup_download_api, name="api_word_native_backup"),
    path("word-native/restore-combined-word/", word_native_restore_combined_word_api, name="api_word_native_restore_combined_word"),
    path("word-native/tests/<int:test_id>/answer-key/source-word/", word_native_answer_source_upload_api, name="api_word_native_answer_source_upload"),
    path("word-native/scan-results/<int:result_id>/answers/<int:question_number>/", word_native_scan_answer_correction_api, name="api_word_native_scan_answer_correction"),
    path("answer-sheet/create/", answer_sheet_create_api, name="answer_sheet_create_api"),
    path(
        "word-native/tests/",
        views.word_native_test_list_api,
        name="api_word_native_test_list",
    ),
    path(
        "word-native/monitorings/",
        views.word_native_monitoring_list_api,
        name="api_word_native_monitoring_list",
    ),
    path(
        "word-native/monitorings/<str:monitoring_id>/",
        views.word_native_monitoring_detail_api,
        name="api_word_native_monitoring_detail",
    ),
    path(
        "word-native/import/",
        views.word_native_import_api,
        name="api_word_native_import",
    ),

    # NEW GENERATION MODES
    path(
        "word-native/import/test-bank/",
        generation_views.word_native_import_test_bank_api,
        name="api_word_native_import_test_bank",
    ),
    path(
        "word-native/import/question-bases/",
        generation_views.word_native_import_question_bases_api,
        name="api_word_native_import_question_bases",
    ),

    path(
        "word-native/import/students/",
        generation_views.word_native_import_students_api,
        name="api_word_native_import_students",
    ),

    # ONLINE TEST API
    path(
        "word-native/tests/<int:test_id>/online/",
        online_views.word_native_online_variants_api,
        name="api_word_native_online_variants",
    ),
    path(
        "word-native/tests/<int:test_id>/online/<int:variant_id>/",
        online_views.word_native_online_variant_api,
        name="api_word_native_online_variant",
    ),
    path(
        "word-native/tests/<int:test_id>/online/<int:variant_id>/questions/<int:question_number>/",
        online_views.word_native_online_question_api,
        name="api_word_native_online_question",
    ),
    path(
        "word-native/tests/<int:test_id>/online/<int:variant_id>/submit/",
        online_views.word_native_online_submit_api,
        name="api_word_native_online_submit",
    ),

    path(
        "word-native/tests/<int:test_id>/",
        views.word_native_test_detail_api,
        name="api_word_native_test_detail",
    ),
    path(
        "word-native/tests/<int:test_id>/zip/",
        views.word_native_zip_download_api,
        name="api_word_native_zip_download",
    ),
    path(
        "word-native/tests/<int:test_id>/questions.pdf/",
        views.word_native_questions_pdf_download_api,
        name="api_word_native_questions_pdf_download",
    ),
    path(
        "word-native/tests/<int:test_id>/answer-sheets.pdf/",
        views.word_native_answer_sheets_pdf_download_api,
        name="api_word_native_answer_sheets_pdf_download",
    ),
    path(
        "word-native/tests/<int:test_id>/check/",
        views.word_native_check_api,
        name="api_word_native_check",
    ),
    path(
        "word-native/variants/<int:variant_id>/",
        views.word_native_variant_detail_api,
        name="api_word_native_variant_detail",
    ),
    path(
        "word-native/variants/<int:variant_id>/download/",
        views.word_native_variant_download_api,
        name="api_word_native_variant_download",
    ),
    path(
        "word-native/check-sessions/<int:session_id>/",
        views.word_native_scan_session_api,
        name="api_word_native_scan_session",
    ),
    path(
        "word-native/check-sessions/<int:session_id>/docx/",
        views.word_native_scan_docx_download_api,
        name="api_word_native_scan_docx_download",
    ),
    path(
        "word-native/check-sessions/<int:session_id>/pdf/",
        views.word_native_scan_pdf_download_api,
        name="api_word_native_scan_pdf_download",
    ),
    path(
        "word-native/check-sessions/<int:session_id>/least-worked/docx/",
        views.word_native_least_worked_questions_docx_download_api,
        name="api_word_native_least_worked_questions_docx_download",
    ),
    path(
        "word-native/check-sessions/<int:session_id>/least-worked/pdf/",
        views.word_native_least_worked_questions_pdf_download_api,
        name="api_word_native_least_worked_questions_pdf_download",
    ),
]

# Katta fayllar Telegramda turishi mumkin: shu manzillar ochilganda ular qaytariladi.
NEEDS_FILES = re.compile(
    r"answer_key|answer_excel|answer_source|native_backup$|online|zip_download|questions_pdf_download"
    r"|variant_download|least_worked")
for pattern in urlpatterns:
    if NEEDS_FILES.search(pattern.name or ""):
        pattern.callback = with_files(pattern.callback)
    elif pattern.name == "api_word_native_test_detail":
        pattern.callback = with_files(pattern.callback, methods=("PUT", "PATCH"))
