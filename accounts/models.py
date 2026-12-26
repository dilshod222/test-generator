from django.conf import settings
from django.db import models


class Activity(models.Model):
    """Foydalanuvchi saytdan oxirgi marta qachon foydalangani."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, primary_key=True)
    last_seen = models.DateTimeField()


class ServerTest(models.Model):
    """Localhostda: internetdagi serverdan olib kelingan test. Localhostda o'chirilsa ham yozuv qoladi, test qayta kelmaydi."""
    remote_id = models.PositiveBigIntegerField(primary_key=True)
    test = models.OneToOneField("exams.WordNativeTest", on_delete=models.SET_NULL, null=True, related_name="+")
    signature = models.CharField(max_length=64)
