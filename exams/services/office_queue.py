"""LibreOffice navbati: kichik serverda bir vaqtda faqat bitta konvertatsiya ishlaydi, qolganlari kutadi.

Sayt va bot alohida dasturlar, shuning uchun navbat umumiy fayldagi qulf orqali. Windowsda Word ishlatiladi,
u yerda navbat kerak emas.
"""
import os
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings

try:
    import fcntl
except ImportError:
    fcntl = None


@contextmanager
def one_at_a_time():
    if fcntl is None:
        yield
        return
    folder = Path(settings.MEDIA_ROOT)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ".libreoffice.lock", "a", encoding="ascii") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # fayl yopilganda yoki dastur o'chganda o'zi bo'shaydi
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
