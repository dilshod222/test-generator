"""Mini ilovadagi "yuklab olish": faylni brauzer emas, bot chatga yuboradi."""
import logging
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from email.message import Message

from django.core.cache import cache
from django.db import close_old_connections
from django.http import Http404, HttpRequest, QueryDict
from django.urls import Resolver404, resolve

from .notify import MAX_FILE
from .service import bot_call

logger = logging.getLogger(__name__)
_worker = ThreadPoolExecutor(max_workers=2, thread_name_prefix="telegram-files")


def queue_file(user, chat, path, fallback_url):
    """Bir faylni ketma-ket bosish bitta xabar beradi. Navbatga qo'yilsa True."""
    key = "tgfile:" + str(chat) + ":" + urllib.parse.quote(path, safe="")[:180]
    if not cache.add(key, 1, 10 * 60):
        return False
    try:
        _worker.submit(_run, user, chat, path, fallback_url, key)
    except Exception:
        cache.delete(key)
        raise
    return True


def _run(user, chat, path, fallback_url, key):
    close_old_connections()
    try:
        send_file(user, chat, path, fallback_url)
    except Exception:
        logger.exception("Fayl botga yuborilmadi: %s", path)
        try:
            bot_call("sendMessage", {"chat_id": chat, "text": "Faylni yuborib bo‘lmadi. Birozdan keyin qayta urinib ko‘ring."})
        except ValueError:
            pass
    finally:
        cache.delete(key)
        close_old_connections()


def file_name(response, path):
    header = Message()
    header["Content-Disposition"] = response.get("Content-Disposition", "")
    name = header.get_filename() or path.partition("?")[0].rstrip("/").rpartition("/")[2] or "fayl"
    return re.sub(r'[\\/:*?"<>|\r\n]+', " ", name).strip()[:150] or "fayl"


def fetch(user, path):
    """Yuklab olish manzilini shu odam nomidan, uning ruxsatlari bilan bajaradi."""
    from accounts.middleware import AccountMiddleware
    from exams.scope import owned_by

    base, _, query = path.partition("?")
    base = urllib.parse.unquote(base)
    request = HttpRequest()
    request.method = "GET"
    request.path = request.path_info = base
    request.GET = QueryDict(query)
    request.META = {"REQUEST_METHOD": "GET", "PATH_INFO": base, "QUERY_STRING": query,
                    "SERVER_NAME": "localhost", "SERVER_PORT": "80"}
    request.user = user
    match = resolve(base)
    request.resolver_match = match
    with owned_by(user.pk):
        AccountMiddleware(None).process_view(request, match.func, match.args, match.kwargs)
        response = match.func(request, *match.args, **match.kwargs)
        if hasattr(response, "render") and not getattr(response, "is_rendered", True):
            response.render()
        content = b"".join(response.streaming_content) if response.streaming else response.content
        response.close()
    return response, content


def send_file(user, chat, path, fallback_url):
    try:
        response, content = fetch(user, path)
    except (Http404, Resolver404):
        response, content = None, b""
    if response is None or response.status_code != 200 or "json" in response.get("Content-Type", ""):
        detail = getattr(response, "data", None)
        detail = detail.get("detail") if isinstance(detail, dict) and response.status_code != 404 else None
        bot_call("sendMessage", {"chat_id": chat, "text": f"Fayl tayyor bo‘lmadi. {detail or 'Fayl topilmadi.'}"[:4000]})
        return
    name = file_name(response, path)
    if len(content) > MAX_FILE:
        # Telegram botlarga 50 MB dan katta fayl yuborishga ruxsat bermaydi.
        bot_call("sendMessage", {
            "chat_id": chat,
            "text": f"{name} hajmi {len(content) // 1024 // 1024} MB. Bot 50 MB gacha fayl yubora oladi, "
                    "shuning uchun uni quyidagi tugma orqali oling. Tugma 5 daqiqa ishlaydi.",
            "reply_markup": {"inline_keyboard": [[{"text": "Yuklab olish", "url": fallback_url()}]]}})
        return
    bot_call("sendDocument", {"chat_id": chat}, (name, content))
