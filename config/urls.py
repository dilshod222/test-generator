from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import RedirectView

from django.http import FileResponse, HttpResponse
from django.http import Http404
from django.core.files.storage import default_storage

from telegram_app.miniapp import add_bridge

def private_media(request, name):
    if not default_storage.exists(name):
        raise Http404
    return FileResponse(default_storage.open(name, "rb"))

def frontend_index(request):
    html = (settings.FRONTEND_DIST_DIR / "index.html").read_bytes()
    return HttpResponse(add_bridge(request, html), content_type="text/html")

urlpatterns = [
    path("telegram/", include("telegram_app.urls")),
    path("accounts/", include("accounts.urls")),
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

if settings.FRONTEND_DIST_DIR:
    urlpatterns.insert(1, re_path(r"^(?!api/|admin/|django/|static/|media/|telegram/|accounts/).*$", frontend_index))

if settings.DEBUG and not settings.PRIVATE_MEDIA:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )

if settings.PRIVATE_MEDIA:
    urlpatterns.insert(0, re_path(r"^media/(?P<name>.+)$", private_media))
