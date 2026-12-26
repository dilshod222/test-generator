"""Saytning o'zini Telegram ichida ochish.

/telegram/app/ Telegram imzosini (initData) tekshiradi. Telegram hisobi sayt hisobiga
bog'langan bo'lsa, odam parolsiz kiradi. Bog'lanmagan bo'lsa kirish/ro'yxatdan o'tish
sahifasi ochiladi va kirgan zahoti bog'lanadi.
Fayllar tashqi brauzerda ochiladi, unda cookie yo'q: ularga qisqa muddatli havola beriladi.
"""
from django.contrib.auth import get_user_model, login, logout
from django.core import signing
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import AllowedUser
from .service import account_id, verified_user

LINK_AGE = 5 * 60
LINK_PARAM = "tgk="


def link_user(request):
    """Bitta fayl manziliga, faqat o'qish uchun berilgan havola egasi yoki None."""
    if request.method not in ("GET", "HEAD") or not request.path_info.startswith("/api/"):
        return None
    base, separator, token = request.get_full_path().rpartition(LINK_PARAM)
    if not separator:
        return None
    try:
        user, path = signing.loads(token, salt="tg-link", max_age=LINK_AGE)
    except (signing.BadSignature, ValueError, TypeError):
        return None
    return user if path == base[:-1] else None


def attach_pending(request, user, telegram_id):
    if telegram_id:
        AllowedUser.objects.update_or_create(user_id=telegram_id, defaults={"account": user})
        request.session["tg"] = telegram_id
    request.session.pop("tg_pending", None)


def detach(request):
    """Telegram ichida "Chiqish": bog'lanish uziladi, boshqa hisobga kirish mumkin bo'ladi."""
    telegram_id = request.session.get("tg")
    if telegram_id and request.user.is_authenticated:
        AllowedUser.objects.filter(user_id=telegram_id, account=request.user).delete()
    return telegram_id


def add_bridge(request, html):
    """Telegram ichida ochilgan sahifaga tugma va fayl havolalari skriptini qo'shadi."""
    if not request.session.get("tg"):
        return html
    scripts = (b'<script src="https://telegram.org/js/telegram-web-app.js"></script>'
               b'<script src="/telegram/bridge.js"></script>')
    return html.replace(b"</head>", scripts + b"</head>", 1)


@never_cache
@require_GET
def app(request):
    return render(request, "telegram_app/app.html")


@require_GET
def bridge(request):
    return render(request, "telegram_app/bridge.js", content_type="application/javascript")


@csrf_exempt
@require_POST
def session(request):
    try:
        telegram_id = verified_user(request.POST.get("init_data", ""))
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({"error": str(exc) or "Botni qayta oching."}, status=403)
    account = account_id(telegram_id)
    # Bitta telefonda bir nechta Telegram hisobi bo'lishi mumkin: eski kirish qolmasin.
    if request.user.is_authenticated and request.user.pk != account:
        logout(request)
    if account:
        if not request.user.is_authenticated:
            login(request, get_user_model().objects.get(pk=account),
                  backend="django.contrib.auth.backends.ModelBackend")
        request.session["tg"] = telegram_id
        return JsonResponse({"url": "/dashboard"})
    request.session["tg_pending"] = telegram_id
    return JsonResponse({"url": "/accounts/login/"})


@csrf_exempt
@require_POST
def link(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Botni qayta oching."}, status=403)
    path = request.POST.get("path", "")
    if not path.startswith("/api/") or LINK_PARAM in path:
        return JsonResponse({"error": "Manzil noto‘g‘ri."}, status=400)
    joiner = "&" if "?" in path else "?"
    return HttpResponse(path + joiner + LINK_PARAM + signing.dumps([request.user.pk, path], salt="tg-link"),
                        content_type="text/plain")
