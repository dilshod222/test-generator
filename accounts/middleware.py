"""Saytga faqat o'z hisobi bilan kirish. Lokal/desktop rejimda o'chirilgan."""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import redirect
from django.utils import timezone

from exams.models import WordNativeScanSession, WordNativeTest, WordNativeVariant
from exams.scope import activate, deactivate, unchanged

from .models import Activity
from .owner import is_owner, owner

PUBLIC = ("/accounts/", "/telegram/")
# Eski Django sahifalarida egalik yo'q, ular faqat asosiy hisobga ochiq.
OWNER_ONLY_MODULES = ("exams.views", "exams.omr_views", "exams.web_views")


def owns_file(name):
    return (WordNativeVariant.objects.filter(docx_file=name).exists()
            or WordNativeTest.objects.filter(original_file=name).exists()
            or WordNativeScanSession.objects.filter(upload_file=name).exists())


def touch(user):
    """Oxirgi faollik. Bazaga ko'pi bilan 5 daqiqada bir marta yoziladi."""
    if cache.add(f"seen:{user.pk}", 1, 5 * 60):
        Activity.objects.update_or_create(user=user, defaults={"last_seen": timezone.now()})


class AccountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.ACCOUNTS:
            # Telegram manzillari cheklovni o'zi yoqadi: u keyingi so'rovga o'tmasin.
            # Kirish so'ralmaydi, lekin boshqa hisoblarning testlari bu yerda ham ko'rinmaydi.
            main = owner()
            with unchanged():
                if main:
                    activate(main.pk)
                return self.get_response(request)
        if not request.user.is_authenticated:
            from telegram_app.miniapp import link_user
            user = get_user_model().objects.filter(pk=link_user(request), is_active=True).first()
            if user:
                request.user = user
        user = request.user
        if not user.is_authenticated and not request.path_info.startswith(PUBLIC):
            if request.path_info.startswith(("/api/", "/media/")):
                return JsonResponse({"detail": "Avval hisobingizga kiring."}, status=401)
            return redirect("/accounts/login/")
        if user.is_authenticated:
            touch(user)
        token = activate(user.pk)
        try:
            return self.get_response(request)
        finally:
            deactivate(token)

    def process_view(self, request, view, args, kwargs):
        if not settings.ACCOUNTS:
            return None
        path = request.path_info
        if path.startswith("/admin/"):
            raise Http404
        if getattr(view, "__module__", "").startswith(OWNER_ONLY_MODULES) and not is_owner(request.user):
            raise Http404
        if path.startswith("/media/") and not owns_file(path[len("/media/"):]) and not is_owner(request.user):
            raise Http404
        return None
