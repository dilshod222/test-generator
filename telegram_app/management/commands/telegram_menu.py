import os
import time
from urllib.parse import urlsplit

from django.core.management.base import BaseCommand, CommandError

from telegram_app.chat import app_markup
from telegram_app.models import AppButton
from telegram_app.notify import send_pending
from telegram_app.service import bot_call, resolve
from telegram_app.storage import sweep


class Command(BaseCommand):
    help = "Botni sayt manziliga ulaydi (tugmalar va chat): telegram_menu https://sayt [--watch]"

    def add_arguments(self, parser):
        parser.add_argument("url")
        parser.add_argument("--watch", action="store_true",
                            help="Boshqa server chatni o'ziga olib qo'ysa, har daqiqada qaytaradi")

    def handle(self, *args, **options):
        url = options["url"].strip().rstrip("/")
        self.secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
        if not url.startswith("https://") or not self.secret:
            raise CommandError("HTTPS manzil va TELEGRAM_WEBHOOK_SECRET kerak.")
        self.webhook, app = url + "/telegram/webhook/", url + "/telegram/app/"
        if options["watch"]:
            ticks = 0
            while True:
                time.sleep(5)
                ticks += 1
                try:
                    send_pending()
                except Exception as exc:
                    self.stderr.write(f"Navbat: {exc}")
                if ticks % 12:
                    continue
                minutes = ticks // 12
                if minutes % 10 == 0:
                    try:
                        sweep()
                    except Exception as exc:
                        self.stderr.write(f"Tozalash: {exc}")
                try:
                    if bot_call("getWebhookInfo").get("url") != self.webhook:
                        self.set_webhook()
                except ValueError as exc:
                    self.stderr.write(str(exc))
        try:
            bot_call("setChatMenuButton", {"menu_button": {
                "type": "web_app", "text": "Test Generator", "web_app": {"url": app}}})
            self.set_webhook()
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        for button in AppButton.objects.all():
            try:
                bot_call("editMessageReplyMarkup", {"chat_id": button.chat_id, "message_id": button.message_id,
                                                    "reply_markup": app_markup(app)})
            except ValueError:
                pass  # xabar o'chirilgan yoki tugma allaqachon shu manzilda
        self.stdout.write("Bot yangi manzilga ulandi.")

    def set_webhook(self):
        data = {"url": self.webhook, "secret_token": self.secret, "allowed_updates": ["message", "callback_query"]}
        try:
            bot_call("setWebhook", data)
        except ValueError:
            # Telegram yangi manzilni hali topa olmasa, IP manzilini o'zimiz aytamiz.
            address = resolve(urlsplit(self.webhook).hostname)
            if not address:
                raise
            bot_call("setWebhook", {**data, "ip_address": address})
