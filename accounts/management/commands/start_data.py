"""Yangi bo'sh serverni boshlash: barcha hisoblar va faqat bitta monitoring testlari.

    python manage.py start_data export FAYL --monitoring 6 [--without 282]    # kompyuterda, bazani o'zgartirmaydi
    python manage.py start_data import FAYL                   # bo'sh serverda

Parollar faqat hash ko'rinishida o'tadi. Tekshirilgan varaqlar, natijalar va o'quvchi ismlari olinmaydi.
"""
import json
import os
import zipfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.dateparse import parse_datetime

from accounts.owner import GROUP, is_owner, owner
from exams.models import WordNativeMonitoring, WordNativeTest
from exams.scope import owned_by_everyone
from exams.services.test_backup import build_backup, restore_backup
from telegram_app.models import AllowedUser

USER_FIELDS = ("username", "password", "first_name", "last_name", "is_active")


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("step", choices=("export", "import"))
        parser.add_argument("file")
        parser.add_argument("--monitoring", type=int)
        parser.add_argument("--without", type=int, nargs="*", default=[], help="monitoringdan olinmaydigan testlar raqami")

    def handle(self, *args, step, file, monitoring, without, **options):
        with owned_by_everyone():
            self.export(file, monitoring, without) if step == "export" else self.load(file)

    def export(self, file, monitoring_id, without):
        from telegram_app.storage import ensure
        monitoring = WordNativeMonitoring.objects.filter(pk=monitoring_id).first()
        if not monitoring:
            raise CommandError("--monitoring raqami kerak.")
        tests = list(monitoring.tests.exclude(pk__in=without).order_by("created_at"))
        if any(test.owner_id != monitoring.owner_id for test in tests):
            raise CommandError("Monitoringda boshqa odamning testi bor.")
        people = [{**{field: getattr(user, field) for field in USER_FIELDS},
                   "joined": user.date_joined.isoformat(), "owner": is_owner(user),
                   "telegram": list(AllowedUser.objects.filter(account=user).values_list("user_id", flat=True))}
                  for user in get_user_model().objects.order_by("pk")]
        # Faylda parol hashlari bor: uni faqat shu foydalanuvchi o'qiy oladi.
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600), "wb") as raw, \
                zipfile.ZipFile(raw, "w") as archive:
            for number, test in enumerate(tests):
                ensure(test.pk)  # katta fayllari Telegramga olingan bo'lsa, qaytarib oladi
                test.refresh_from_db()
                if test.variants.exclude(student_full_name="").exists():
                    raise CommandError(f"“{test.title}” variantlarida o'quvchi ismlari bor.")
                archive.writestr(f"{number}.testgen", build_backup(test))
            archive.writestr("start.json", json.dumps({
                "users": people,
                "monitoring": {"title": monitoring.title, "owner": monitoring.owner.username,
                               "created": monitoring.created_at.isoformat()},
                "tests": [test.created_at.isoformat() for test in tests]}, ensure_ascii=False))
        self.stdout.write(f"{len(people)} ta hisob, “{monitoring.title}”: {len(tests)} ta test, {os.path.getsize(file) >> 20} MB")

    @transaction.atomic
    def load(self, file):
        User = get_user_model()
        main = owner()
        if WordNativeTest.objects.exists() or User.objects.exclude(pk=main.pk if main else None).exists():
            raise CommandError("Server bo'sh emas, hech narsa o'zgartirilmadi.")
        with zipfile.ZipFile(file) as archive:
            data = json.loads(archive.read("start.json"))
            accounts = {}
            for person in data["users"]:
                user = main if person["owner"] and main else User()
                for field in USER_FIELDS:
                    setattr(user, field, person[field])
                user.date_joined = parse_datetime(person["joined"])
                user.save()
                if person["owner"]:
                    user.groups.add(Group.objects.get_or_create(name=GROUP)[0])
                for telegram_id in person["telegram"]:
                    AllowedUser.objects.update_or_create(user_id=telegram_id, defaults={"account": user})
                accounts[user.username] = user
            holder = accounts[data["monitoring"]["owner"]]
            monitoring = WordNativeMonitoring.objects.create(title=data["monitoring"]["title"], owner=holder)
            WordNativeMonitoring.objects.filter(pk=monitoring.pk).update(created_at=parse_datetime(data["monitoring"]["created"]))
            for number, created in enumerate(data["tests"]):
                test = restore_backup(BytesIO(archive.read(f"{number}.testgen")))
                WordNativeTest.objects.filter(pk=test.pk).update(
                    owner=holder, monitoring=monitoring, created_at=parse_datetime(created))
        self.stdout.write(f"{len(accounts)} ta hisob, “{monitoring.title}”: {len(data['tests'])} ta test")
