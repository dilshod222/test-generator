"""Asosiy hisob (sayt egasi). Login o'zgarsa ham guruh orqali taniladi."""
from django.conf import settings
from django.contrib.auth import get_user_model

GROUP = "asosiy-hisob"


def owner():
    return get_user_model().objects.filter(groups__name=GROUP).order_by("pk").first()


def acting_owner(request):
    """So'rov sayt egasidan kelgan bo'lsa, uning hisobi, aks holda None.

    Lokal rejimda kirish yo'q: shu kompyuterning o'zida ochilgan sahifa egasiniki.
    Tunnel, Wi-Fi va begona sahifalardan kelgan so'rovlar bunga kirmaydi.
    """
    if settings.ACCOUNTS:
        return request.user if is_owner(request.user) else None
    host, origin = request.META.get("HTTP_HOST", ""), request.META.get("HTTP_ORIGIN")
    local = (request.META.get("REMOTE_ADDR") in ("127.0.0.1", "::1")
             and host.rpartition(":")[0] in ("localhost", "127.0.0.1")
             and origin in (None, f"http://{host}")
             and not any(name in request.META for name in ("HTTP_CF_CONNECTING_IP", "HTTP_X_FORWARDED_FOR")))
    return owner() if local else None


def is_owner(user):
    return user.is_authenticated and user.groups.filter(name=GROUP).exists()
