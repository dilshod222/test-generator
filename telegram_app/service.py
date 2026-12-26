import hashlib
import hmac
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

from django.conf import settings


def account_id(telegram_id):
    """Telegram hisobiga bog'langan faol sayt hisobi yoki None."""
    from .models import AllowedUser
    return AllowedUser.objects.filter(
        user_id=telegram_id, account__is_active=True).values_list("account_id", flat=True).first()


def authenticated_user(raw):
    """Imzoni tekshiradi va so'rovni shu odamning testlari bilan cheklaydi."""
    from exams.scope import activate
    user_id = verified_user(raw)
    account = account_id(user_id)
    if not account:
        raise ValueError("Bu hisobga ruxsat berilmagan.")
    activate(account)
    return user_id


def verified_user(raw):
    """Telegram imzosini tekshiradi. Hisobga ruxsat borligini tekshirmaydi."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token or not raw:
        raise ValueError("Telegram orqali ruxsat berilmagan.")
    pairs = urllib.parse.parse_qsl(raw, keep_blank_values=True, strict_parsing=True)
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Telegram ma’lumotlari noto‘g‘ri.")
    received = fields.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise ValueError("Telegram imzosi tasdiqlanmadi.")
    age = time.time() - int(fields.get("auth_date", "0"))
    if age < -30 or age > 3600:
        raise ValueError("Mini ilovani qayta oching.")
    user = json.loads(fields.get("user", "{}"))
    user_id = int(user.get("id", 0))
    if not user_id:
        raise ValueError("Telegram ma’lumotlari noto‘g‘ri.")
    return user_id


def _reading_token():
    """Localhostda token muhitda yo'q. Faylni o'qib olish uchun .env.server'dagisi yetadi, xabar yuborilmaydi."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token and settings.DEBUG:
        try:
            lines = (settings.BASE_DIR / ".env.server").read_text(encoding="utf-8").splitlines()
        except OSError:
            return ""
        token = next((line.split("=", 1)[1].strip() for line in lines if line.startswith("TELEGRAM_BOT_TOKEN=")), "")
    return token


def download_file(file_id):
    """Bot yuborgan faylni Telegramdan qaytarib oladi (20 MB gacha)."""
    token = _reading_token()
    path = bot_call("getFile", {"file_id": file_id}, token=token).get("file_path", "")
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/file/bot{token}/{urllib.parse.quote(path)}", timeout=60) as response:
            return response.read()
    except Exception:
        raise ValueError("Telegramdan fayl olinmadi.") from None


def resolve(host):
    """Manzilni to'g'ridan-to'g'ri Cloudflare DNS'dan so'raydi: yangi havolani oddiy DNS bir necha daqiqa topmaydi."""
    request = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A",
                                     headers={"Accept": "application/dns-json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return next((a["data"] for a in json.load(response).get("Answer", []) if a["type"] == 1), None)
    except Exception:
        return None


def bot_call(method, payload=None, document=None, token=None):
    token = token or os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise ValueError("Telegram bot tokeni sozlanmagan.")
    url = f"https://api.telegram.org/bot{token}/{method}"
    payload = payload or {}
    if document:
        filename, content = document
        boundary = uuid.uuid4().hex
        parts = []
        for key, value in payload.items():
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n".encode())
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{filename}\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode())
        parts.extend([content, f"\r\n--{boundary}--\r\n".encode()])
        request = urllib.request.Request(url, b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    else:
        request = urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
    except Exception:
        # Telegram manzilida token bor. Xatoga URLni qo‘shmaymiz.
        raise ValueError("Telegramga ulanish amalga oshmadi.") from None
    if not result.get("ok"):
        raise ValueError("Telegram so‘rovni qabul qilmadi.")
    return result.get("result")
