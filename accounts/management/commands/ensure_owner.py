import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.owner import GROUP, owner
from exams.models import WordNativeMonitoring, WordNativeTest
from telegram_app.models import AllowedUser


class Command(BaseCommand):
    help = "Asosiy hisobni (SITE_USERNAME) ochadi va egasiz testlarni unga biriktiradi."

    @transaction.atomic
    def handle(self, *args, **options):
        username, password = os.getenv("SITE_USERNAME", ""), os.getenv("SITE_PASSWORD", "")
        if not username:
            raise CommandError("SITE_USERNAME kerak.")
        user = owner()
        if not user:
            if get_user_model().objects.filter(username__iexact=username).exists():
                raise CommandError(f"“{username}” logini boshqa odamga tegishli.")
            user = get_user_model().objects.create_user(username, password=password or None)  # parolsiz: start_data keyin o'rnatadi
            user.groups.add(Group.objects.get_or_create(name=GROUP)[0])
        tests = WordNativeTest.objects.filter(owner=None).update(owner=user)
        WordNativeMonitoring.objects.filter(owner=None).update(owner=user)
        AllowedUser.objects.filter(account=None).update(account=user)
        for value in os.getenv("TELEGRAM_ALLOWED_IDS", "").split(","):
            if value.strip().isdigit():
                AllowedUser.objects.get_or_create(user_id=int(value), defaults={"account": user})
        self.stdout.write(f"Asosiy hisob: {user.username}. Biriktirilgan testlar: {tests}.")
