from django.urls import path

from . import views

urlpatterns = [
    path(
        "word-native/tests/",
        views.word_native_test_list_api,
        name="api_word_native_test_list",
    ),
    path(
        "word-native/import/",
        views.word_native_import_api,
        name="api_word_native_import",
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
]