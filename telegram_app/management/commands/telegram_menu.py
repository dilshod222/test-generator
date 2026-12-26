from django.core.management.base import BaseCommand, CommandError

from telegram_app.service import bot_call


class Command(BaseCommand):
    help = "Botdagi menyu tugmasini Mini App manziliga ulaydi: telegram_menu https://sayt"

    def add_arguments(self, parser):
        parser.add_argument("url")

    def handle(self, *args, **options):
        url = options["url"].strip().rstrip("/")
        if not url.startswith("https://"):
            raise CommandError("HTTPS manzil kerak.")
        try:
            bot_call("setChatMenuButton", {"menu_button": {
                "type": "web_app", "text": "Test Generator", "web_app": {"url": url + "/telegram/app/"}}})
        except ValueError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write("Botdagi tugma yangi manzilga ulandi.")
