from django.urls import path

from exams.api_views.word_native_online import views

urlpatterns = [
    path(
        "word-native/tests/<int:test_id>/online/",
        views.word_native_online_variants_api,
        name="word_native_online_variants_api",
    ),
    path(
        "word-native/tests/<int:test_id>/online/<int:variant_id>/",
        views.word_native_online_variant_api,
        name="word_native_online_variant_api",
    ),
    path(
        "word-native/tests/<int:test_id>/online/<int:variant_id>/submit/",
        views.word_native_online_submit_api,
        name="word_native_online_submit_api",
    ),
]