from django.urls import path

from . import views
from . import omr_views
from . import word_native_views

urlpatterns = [
    path('', views.home, name='home'),


path(
    'answer-sheet/create/',
    views.answer_sheet_create,
    name='answer_sheet_create',
),


    # Test banklar
    path('sets/', views.question_set_list, name='question_set_list'),
    path('sets/add/', views.question_set_create, name='question_set_create'),
    path('sets/import-word/', views.question_set_import_word, name='question_set_import_word'),

    path('sets/<int:question_set_id>/', views.question_set_detail, name='question_set_detail'),
    path('sets/<int:question_set_id>/edit/', views.question_set_edit, name='question_set_edit'),
    path('sets/<int:question_set_id>/delete/', views.question_set_delete, name='question_set_delete'),

    path('sets/<int:question_set_id>/questions/add/', views.question_create, name='question_create'),
    path('questions/<int:question_id>/edit/', views.question_edit, name='question_edit'),
    path('questions/<int:question_id>/delete/', views.question_delete, name='question_delete'),

    path(
        'sets/<int:question_set_id>/generate/',
        views.generate_from_question_set,
        name='generate_from_question_set',
    ),

    # Generated tests
    path('generated/', views.generated_test_list, name='generated_test_list'),
    path('generated/<int:generated_test_id>/', views.generated_test_detail, name='generated_test_detail'),
    path('generated/<int:generated_test_id>/edit/', views.generated_test_edit, name='generated_test_edit'),
    path('generated/<int:generated_test_id>/delete/', views.generated_test_delete, name='generated_test_delete'),

    path('variants/<int:variant_id>/pdf/', views.variant_pdf_download, name='variant_pdf_download'),
    path('variants/<int:variant_id>/docx/', views.variant_docx_download, name='variant_docx_download'),

    # Word native import
    path(
        'sets/import-word-native/',
        word_native_views.word_native_random_import_view,
        name='question_set_import_word_native',
    ),

    path(
        'word-native/',
        word_native_views.word_native_test_list_view,
        name='word_native_test_list',
    ),

    path(
        'word-native/<int:native_test_id>/',
        word_native_views.word_native_test_detail_view,
        name='word_native_test_detail',
    ),

    path(
        'word-native/<int:native_test_id>/edit/',
        word_native_views.word_native_test_edit_view,
        name='word_native_test_edit',
    ),

    path(
        'word-native/<int:native_test_id>/delete/',
        word_native_views.word_native_test_delete_view,
        name='word_native_test_delete',
    ),

    path(
        'word-native/<int:native_test_id>/download-zip/',
        word_native_views.word_native_zip_download_view,
        name='word_native_zip_download',
    ),

    path(
        'word-native/variant/<int:variant_id>/download/',
        word_native_views.word_native_variant_download_view,
        name='word_native_variant_download',
    ),

    # Word native OMR check
    path(
        'word-native/<int:native_test_id>/check/',
        word_native_views.word_native_check_upload_view,
        name='word_native_check',
    ),

    path(
        'word-native/check-session/<int:session_id>/',
        word_native_views.word_native_scan_result_view,
        name='word_native_scan_result',
    ),

    path(
        'word-native/check-session/<int:session_id>/docx/',
        word_native_views.word_native_scan_docx_download_view,
        name='word_native_scan_docx_download',
    ),

    path(
        'word-native/check-session/<int:session_id>/excel/',
        word_native_views.word_native_scan_excel_download_view,
        name='word_native_scan_excel_download',
    ),

    # Old OMR for generated tests
    path(
        'generated/<int:generated_test_id>/scan/',
        omr_views.scan_answer_sheet_view,
        name='scan_answer_sheet',
    ),

    path(
        'generated/<int:generated_test_id>/scan/report/',
        omr_views.scan_report_download,
        name='scan_report_download',
    ),
]
