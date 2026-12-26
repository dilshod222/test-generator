from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404, HttpResponse
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from django.views.static import serve

from telegram_app.miniapp import add_bridge


def frontend_index(request, *args, **kwargs):
    """React ilovasi: /dashboard/... kabi barcha sahifalar uchun index.html."""
    index_file = settings.FRONTEND_DIST_DIR / "index.html"
    if not index_file.exists():
        raise Http404("Frontend build topilmadi.")
    return HttpResponse(add_bridge(request, index_file.read_bytes()), content_type="text/html")


urlpatterns = [
    path("telegram/", include("telegram_app.urls")),
    path("accounts/", include("accounts.urls")),
    path("admin/", admin.site.urls),

    # REST API
    path("api/", include("api.urls")),

    # Eski Django sahifalari doim /django/... da ishlaydi
    path("django/", include("exams.urls")),
]

if settings.FRONTEND_DIST_DIR:
    # Server rejimi: React build shu Django orqali beriladi (bitta domen, bitta port).
    urlpatterns += [
        re_path(r"^(?!api/|admin/|django/|static/|media/|telegram/|accounts/).*$", frontend_index, name="frontend"),
    ]
else:
    # Lokal rejim — eski xatti-harakat o'zgarmaydi.
    urlpatterns = [
        path(
            "",
            RedirectView.as_view(url="/dashboard/", permanent=False),
            name="root",
        ),
        path("", include("exams.urls")),
    ] + urlpatterns

# Yuklangan fayllar (docx, rasm) — lokal rejimda va bitta serverli o'rnatishda.
if settings.DEBUG and not settings.PRIVATE_MEDIA:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
elif settings.FRONTEND_DIST_DIR and not settings.PRIVATE_MEDIA:
    # static() DEBUG=False bo'lsa hech narsa qaytarmaydi — bitta foydalanuvchili
    # kichik server uchun media fayllarni Django o'zi beradi.
    urlpatterns.insert(
        0,
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    )
