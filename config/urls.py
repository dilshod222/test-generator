from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path(
        "",
        RedirectView.as_view(url="/dashboard/", permanent=False),
        name="root",
    ),

    path("admin/", admin.site.urls),

    # Asosiy eski Django sahifalar
    path("", include("exams.urls")),

    # Vaqtincha eski /django/... yo‘li ham ishlasin
    path("django/", include("exams.urls")),

    # REST API
    path("api/", include("api.urls")),
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )