import os
from django.core.management.base import BaseCommand, CommandError
from telegram_app.service import bot_call


class Command(BaseCommand):
    help = "Telegram webhook manzilini sozlaydi."

    def handle(self, *args, **options):
        if os.getenv("TELEGRAM_PRIMARY") != "1":
            self.stdout.write("Bot boshqa serverda ishlaydi (TELEGRAM_PRIMARY=1 emas).")
            return
        base = os.getenv("TELEGRAM_WEBAPP_URL") or (
            os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/") + "/telegram/app/"
        )
        secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
        if not base.startswith("https://") or not secret:
            raise CommandError("HTTPS manzili va TELEGRAM_WEBHOOK_SECRET kerak.")
        from urllib.parse import urlsplit
        parsed = urlsplit(base)
        webhook = f"{parsed.scheme}://{parsed.netloc}/telegram/webhook/"
        try:
            bot = bot_call("getMe")
            if bot.get("username", "").lower() != "test_generators_bot":
                raise CommandError("Token @test_generators_bot botiga tegishli emas.")
            bot_call("setWebhook", {"url": webhook, "secret_token": secret,
                                   "allowed_updates": ["message", "callback_query"]})
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write("Telegram webhook sozlandi.")
