from django.urls import path
from . import views
from . import omr_views

urlpatterns = [
    path('', views.home, name='home'),

    path('sets/', views.question_set_list, name='question_set_list'),
    path('sets/add/', views.question_set_create, name='question_set_create'),
    path('sets/<int:question_set_id>/', views.question_set_detail, name='question_set_detail'),
    path('sets/<int:question_set_id>/edit/', views.question_set_edit, name='question_set_edit'),
    path('sets/<int:question_set_id>/delete/', views.question_set_delete, name='question_set_delete'),

    path('sets/<int:question_set_id>/questions/add/', views.question_create, name='question_create'),
    path('questions/<int:question_id>/edit/', views.question_edit, name='question_edit'),
    path('questions/<int:question_id>/delete/', views.question_delete, name='question_delete'),

    path('sets/<int:question_set_id>/generate/', views.generate_from_question_set, name='generate_from_question_set'),

    path('generated/', views.generated_test_list, name='generated_test_list'),
    path('generated/<int:generated_test_id>/', views.generated_test_detail, name='generated_test_detail'),
    path('generated/<int:generated_test_id>/edit/', views.generated_test_edit, name='generated_test_edit'),
    path('generated/<int:generated_test_id>/delete/', views.generated_test_delete, name='generated_test_delete'),

    path('variants/<int:variant_id>/pdf/', views.variant_pdf_download, name='variant_pdf_download'),
    path('variants/<int:variant_id>/docx/', views.variant_docx_download, name='variant_docx_download'),

    path(
        'generated/<int:generated_test_id>/scan/',
        omr_views.scan_answer_sheet_view,
        name='scan_answer_sheet'
    ),
    path(
        'generated/<int:generated_test_id>/scan/report/',
        omr_views.scan_report_download,
        name='scan_report_download'
    ),
]