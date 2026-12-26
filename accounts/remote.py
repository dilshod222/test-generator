"""Localhostdagi admin panel internetdagi serverning foydalanuvchilarini ko'rsatadi.

Ikkala tomon bitta maxfiy kalitni biladi: serverda ADMIN_API_KEY (deploy/.env), kompyuterda SERVER_URL va
SERVER_ADMIN_KEY (.env.server). Kalit faqat HTTPS orqali yuboriladi. Foydalanuvchilardan faqat ism, login,
sanalar va sonlar, testlardan esa faqat sayt egasining o'z testlari uzatiladi.
"""
import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

KEY_LENGTH = 32


def key_is_valid(request):
    """Serverda: so'rov kaliti to'g'rimi. Kalit sozlanmagan bo'lsa, bu yo'l butunlay yopiq."""
    key = os.getenv("ADMIN_API_KEY", "")
    given = request.META.get("HTTP_AUTHORIZATION", "")
    return (len(key) >= KEY_LENGTH and request.is_secure()
            and hmac.compare_digest(given.encode(), f"Bearer {key}".encode()))


def connection():
    """Kompyuterda: (manzil, kalit) yoki None. Har safar o'qiladi, sozlangach localhostni qayta yoqish shart emas."""
    if settings.ACCOUNTS:
        return None
    try:
        lines = (settings.BASE_DIR / ".env.server").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    url, key = values.get("SERVER_URL", "").strip().rstrip("/"), values.get("SERVER_ADMIN_KEY", "").strip()
    return (url, key) if url.startswith("https://") and len(key) >= KEY_LENGTH else None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # kalit boshqa manzilga o'tib ketmasin


def call(path, data=None, raw=False):
    """Serverga so'rov. (status, javob) qaytaradi, server javob bermasa OSError. raw=True: fayl."""
    url, key = connection()
    request = urllib.request.Request(url + path, headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
                                     data=None if data is None else urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=120 if raw else 10) as response:
            return response.status, response.read() if raw else json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.load(error)
        except ValueError:
            return error.code, {}
    except ValueError as error:
        raise OSError("Server javobi tushunarsiz") from error
