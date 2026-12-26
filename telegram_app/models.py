from django.conf import settings
from django.db import models


class MiniTest(models.Model):
    owner_id = models.BigIntegerField(db_index=True)
    monitoring = models.CharField(max_length=100, default="")
    title = models.CharField(max_length=160)
    mapping = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)


class ChatState(models.Model):
    owner_id = models.BigIntegerField(primary_key=True)
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)


class AppButton(models.Model):
    """Chatdagi ilova tugmasi bor oxirgi xabar. Manzil o'zgarsa, tugma ham yangilanadi."""
    chat_id = models.BigIntegerField(primary_key=True)
    message_id = models.BigIntegerField()


class AllowedUser(models.Model):
    """Telegram hisobi (user_id) va u bog'langan sayt hisobi (account)."""
    user_id = models.BigIntegerField(primary_key=True)
    account = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class TestFile(models.Model):
    """Testning Telegramdagi tiklash fayli. local: katta fayllar hozir serverda ham bor."""
    test = models.OneToOneField("exams.WordNativeTest", on_delete=models.CASCADE, primary_key=True, related_name="+")
    file_id = models.CharField(max_length=255)
    signature = models.CharField(max_length=64)
    local = models.BooleanField(default=True)
    used_at = models.DateTimeField()


class PendingTest(models.Model):
    """Botga hali yuborilmagan test. Server o'chib qolsa yoki test localhostda tuzilsa, bot kuzatuvchisi yuboradi."""
    test = models.OneToOneField("exams.WordNativeTest", on_delete=models.CASCADE, primary_key=True, related_name="+")
    created = models.BooleanField()
    attempts = models.PositiveSmallIntegerField(default=0)
    taken_at = models.DateTimeField(null=True)
