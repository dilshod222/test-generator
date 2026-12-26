"""
Butun saytni bitta login/parol bilan yopadi (HTTP Basic Auth).

SITE_USERNAME va SITE_PASSWORD muhit o'zgaruvchilari berilmasa — hech narsa
qilmaydi (lokal va desktop rejim avvalgidek ishlaydi). Brauzer/telefon parolni
bir marta so'raydi va eslab qoladi.
"""

import base64
import hmac
import os

from django.http import HttpResponse


class SiteBasicAuthMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.username = os.getenv("SITE_USERNAME", "")
        self.password = os.getenv("SITE_PASSWORD", "")

    def __call__(self, request):
        if request.path.startswith("/telegram/"):
            return self.get_response(request)
        if not self.username or not self.password:
            return self.get_response(request)

        # Telegram Mini App: imzolangan cookie yoki qisqa muddatli fayl havolasi.
        from telegram_app.miniapp import has_access
        if has_access(request):
            return self.get_response(request)

        header = request.META.get("HTTP_AUTHORIZATION", "")
        if header.startswith("Basic "):
            try:
                decoded = base64.b64decode(header[6:]).decode("utf-8")
                username, _, password = decoded.partition(":")
            except Exception:
                username, password = "", ""
            if hmac.compare_digest(username, self.username) and hmac.compare_digest(password, self.password):
                # Site credentials are already verified. DRF must not try to
                # authenticate them again as a Django user.
                request.META.pop("HTTP_AUTHORIZATION", None)
                return self.get_response(request)

        response = HttpResponse("Kirish uchun login va parol kerak.", status=401)
        response["WWW-Authenticate"] = 'Basic realm="Test Generator", charset="UTF-8"'
        return response
