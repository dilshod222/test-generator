"""Har kim faqat o'z testlarini ko'rishi uchun markaziy cheklov.

So'rov davomida joriy foydalanuvchi shu yerda turadi va modellarning `objects`
menejeri faqat uning yozuvlarini qaytaradi. So'rovdan tashqarida (buyruqlar,
fon oqimlari) va hisoblar o'chirilgan lokal rejimda cheklov yo'q.
"""
from contextlib import contextmanager
from contextvars import ContextVar

from django.db import models

_user = ContextVar("exams_scope_user", default=None)  # None: cheklov yo'q, 0: hech kim


def current_owner():
    return _user.get()


def activate(user_id):
    return _user.set(user_id or 0)


def deactivate(token):
    _user.reset(token)


@contextmanager
def owned_by(user_id):
    token = activate(user_id)
    try:
        yield
    finally:
        deactivate(token)


@contextmanager
def owned_by_everyone():
    """Cheklovsiz. Faqat sayt egasining umumiy hisobi uchun."""
    token = _user.set(None)
    try:
        yield
    finally:
        _user.reset(token)


@contextmanager
def unchanged():
    """Ichkarida yoqilgan cheklovni chiqishda bekor qiladi."""
    token = _user.set(_user.get())
    try:
        yield
    finally:
        _user.reset(token)


class OwnedManager(models.Manager):
    owner_path = "owner"

    def get_queryset(self):
        queryset = super().get_queryset()
        owner = current_owner()
        return queryset if owner is None else queryset.filter(**{self.owner_path: owner})


# Bog'lanish menejerlari (native_test.variants) shu sinflardan meros oladi,
# shuning uchun yo'l konstruktorda emas, sinfning o'zida turadi.
class OwnedByTestManager(OwnedManager):
    owner_path = "native_test__owner"


class OwnedBySessionManager(OwnedManager):
    owner_path = "session__native_test__owner"


def default_owner_id():
    """Yangi yozuv egasi: joriy foydalanuvchi, lokal rejimda esa asosiy hisob."""
    owner = current_owner()
    if owner is not None:
        if not owner:
            raise PermissionError("Avval hisobingizga kiring.")
        return owner
    from accounts.owner import owner as main_account
    return getattr(main_account(), "pk", None)
