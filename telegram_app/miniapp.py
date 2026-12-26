"""Saytning o'zini Telegram ichida ochish.

Telegram oynasi brauzerning login/parol so'rovini ko'rsatmaydi. Shuning uchun:
1. /telegram/app/ Telegram imzosini (initData) tekshiradi;
2. notanish hisobdan bir marta sayt login/paroli so'raladi va hisob eslab qolinadi;
3. imzolangan cookie beriladi, SiteBasicAuthMiddleware uni qabul qiladi.
Fayllar tashqi brauzerda ochiladi, unda cookie yo'q: ularga qisqa muddatli havola beriladi.
"""
import hmac
import os

from django.core import signing
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .models import AllowedUser
from .service import is_allowed, verified_user

COOKIE = "tg_session"
COOKIE_AGE = 12 * 60 * 60
LINK_AGE = 5 * 60
LINK_PARAM = "tgk="


def session_user(request):
    try:
        return signing.loads(request.COOKIES.get(COOKIE, ""), salt="tg-session", max_age=COOKIE_AGE)
    except signing.BadSignature:
        return None


def link_is_valid(request):
    """Faqat bitta fayl manziliga, faqat o'qish uchun berilgan havola."""
    if request.method not in ("GET", "HEAD"):
        return False
    base, separator, token = request.get_full_path().rpartition(LINK_PARAM)
    if not separator:
        return False
    try:
        return signing.loads(token, salt="tg-link", max_age=LINK_AGE) == base[:-1]
    except signing.BadSignature:
        return False


def has_access(request):
    return session_user(request) is not None or link_is_valid(request)


def add_bridge(request, html):
    """Telegram ichida ochilgan sahifaga tugma va fayl havolalari skriptini qo'shadi."""
    if session_user(request) is None:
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
        user = verified_user(request.POST.get("init_data", ""))
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({"error": str(exc) or "Botni qayta oching."}, status=403)
    if not is_allowed(user):
        username, password = os.getenv("SITE_USERNAME", ""), os.getenv("SITE_PASSWORD", "")
        given = request.POST.get("password", "")
        if not given:
            return JsonResponse({"login": True}, status=401)
        ok = username and password and hmac.compare_digest(
            f"{request.POST.get('username', '')}:{given}".encode(), f"{username}:{password}".encode())
        if not ok:
            return JsonResponse({"login": True, "error": "Login yoki parol noto‘g‘ri."}, status=401)
        AllowedUser.objects.get_or_create(user_id=user)
    response = JsonResponse({"ok": True})
    response.set_cookie(COOKIE, signing.dumps(user, salt="tg-session"), max_age=COOKIE_AGE,
                        httponly=True, secure=request.is_secure(), samesite="Lax")
    return response


@csrf_exempt
@require_POST
def link(request):
    if session_user(request) is None:
        return JsonResponse({"error": "Botni qayta oching."}, status=403)
    path = request.POST.get("path", "")
    if not path.startswith("/api/") or LINK_PARAM in path:
        return JsonResponse({"error": "Manzil noto‘g‘ri."}, status=400)
    joiner = "&" if "?" in path else "?"
    return HttpResponse(path + joiner + LINK_PARAM + signing.dumps(path, salt="tg-link"),
                        content_type="text/plain")
