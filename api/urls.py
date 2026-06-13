from django.urls import path

from . import views
from exams import word_native_online_api as online_views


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