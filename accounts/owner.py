"""Asosiy hisob (sayt egasi). Login o'zgarsa ham guruh orqali taniladi."""
from django.contrib.auth import get_user_model

GROUP = "asosiy-hisob"


def owner():
    return get_user_model().objects.filter(groups__name=GROUP).order_by("pk").first()


def is_owner(user):
    return user.is_authenticated and user.groups.filter(name=GROUP).exists()
