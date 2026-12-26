from django.conf import settings
from django.db import models


class Activity(models.Model):
    """Foydalanuvchi saytdan oxirgi marta qachon foydalangani."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True)
    last_seen = models.DateTimeField()
