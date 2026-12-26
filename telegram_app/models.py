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


class AllowedUser(models.Model):
    """Mini App'ga sayt paroli bilan bir marta kirgan Telegram hisobi."""
    user_id = models.BigIntegerField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True)
