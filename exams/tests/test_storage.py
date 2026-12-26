import os
import time
from unittest.mock import patch

from exams.models import WordNativeTest
from telegram_app.models import AllowedUser, TestFile
from telegram_app.notify import send_test

from .test_backup import BackupTests as Base, text_of

IMAGE = {"text": "", "images": [{"data_url": "data:image/png;base64," + "A" * 900}]}


class StorageTests(Base):
    """Bot yuborgandan keyin serverda faqat kichik ma'lumot qoladi, fayl esa qaytadan olinadi."""
    test_other_account_restores_the_same_test = test_broken_files_are_refused = None

    def setUp(self):
        super().setUp()
        AllowedUser.objects.create(user_id=777, account=self.a)
        for variant in self.test.variants.all():
            variant.answer_rows[0].update(question_content=IMAGE, options=[{"label": "A", "content": IMAGE}])
            variant.save()
        self.rows = list(self.test.variants.values_list("answer_rows", flat=True))
        self.telegram, self.accept = {}, True

    def bot(self, method, payload=None, document=None):
        if not self.accept:
            raise ValueError("Telegram ishlamayapti")
        if document:
            file_id = f"id{len(self.telegram)}"
            self.telegram[file_id] = document[1]
            return {"message_id": 1, "document": {"file_id": file_id}}
        return {"message_id": 1}

    def send(self, created=True):
        pdf = "exams.services.word_native_zip_builder.build_combined_questions_pdf_from_saved_variants"
        with patch("telegram_app.notify.bot_call", self.bot), patch(pdf, return_value=b"%PDF"), \
                self.captureOnCommitCallbacks(execute=True):
            send_test(self.test.pk, created)

    def files(self):
        return [v.docx_file.storage.exists(v.docx_file.name) for v in self.test.variants.all()] + [
            self.test.original_file.storage.exists(self.test.original_file.name)]

    def test_nothing_is_removed_until_telegram_confirms(self):
        self.accept = False
        self.send()
        self.assertEqual(self.files(), [True] * 3)
        self.assertFalse(TestFile.objects.exists())

    def test_files_leave_and_come_back(self):
        self.send()
        self.assertEqual(self.files(), [False] * 3)
        rows = self.test.variants.first().answer_rows
        self.assertNotIn("data_url", str(rows))
        self.assertEqual(self.test.variants.first().answer_key, {"1": "A", "2": "C"})
        self.client.force_login(self.a)
        url = f"/api/word-native/tests/{self.test.pk}/backup/"
        with patch("telegram_app.storage.download_file", side_effect=ValueError):
            self.assertEqual(self.client.get(url).status_code, 503)
        with patch("telegram_app.storage.download_file", self.telegram.get) as _:
            self.client.force_login(self.b)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.files(), [False] * 3)
            self.client.force_login(self.a)
            self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.files(), [True] * 3)
        self.assertEqual([text_of(v.docx_file) for v in self.test.variants.all()], [["variant 1"], ["variant 18"]])
        self.assertEqual(list(self.test.variants.values_list("answer_rows", flat=True)), self.rows)

    def test_changed_test_is_kept(self):
        self.send()
        with patch("telegram_app.storage.download_file", self.telegram.get):
            from telegram_app.storage import ensure, release
            ensure(self.test.pk)
        self.test.variants.filter(variant_number=1).update(answer_key={"1": "B", "2": "C"})
        with self.captureOnCommitCallbacks(execute=True):
            self.assertFalse(release(self.test.pk))
        self.assertEqual(self.files(), [True] * 3)

    def test_cache_keeps_ready_files_and_drops_deleted_or_oldest(self):
        from django.conf import settings
        from telegram_app.storage import clear_cache
        root = os.path.join(settings.MEDIA_ROOT, "word_native", "cache", "questions_pdf")
        mine, now = self.test.pk, time.time()
        ages = {f"test_{mine}_a.pdf": 9000, f"questions_only_{mine}_a.pdf": 8000, f"test_{mine}_parts/x.pdf": 7000,
                "test_999999_a.pdf": 9000, "test_999998_a.pdf": 10, "boshqa.txt": 9000}
        for name, age in ages.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as target:
                target.write(b"12345")
            os.utime(path, (now - age, now - age))
        left = lambda: [name for name in ages if os.path.exists(os.path.join(root, name))]
        clear_cache()  # o'chirilgan testniki ketadi, hozirgina yozilgani va tayyor nusxalar qoladi
        self.assertEqual(left(), [name for name in ages if name != "test_999999_a.pdf"])
        clear_cache(limit=12)  # joy yetmasa, eng uzoq ishlatilmagani ketadi
        self.assertEqual(left(), [f"test_{mine}_parts/x.pdf", "test_999998_a.pdf", "boshqa.txt"])

    def test_unsent_test_waits_for_the_bot_watcher(self):
        from telegram_app.models import PendingTest
        from telegram_app.notify import notify_test, send_pending
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": ""}):  # localhostda token yo'q
            notify_test(self.test, created=True)
        self.assertFalse(self.telegram)
        pdf = "exams.services.word_native_zip_builder.build_combined_questions_pdf_from_saved_variants"
        with patch("telegram_app.notify.bot_call", self.bot), patch(pdf, return_value=b"%PDF"), \
                patch("telegram_app.notify.close_old_connections"):
            self.accept = False
            send_pending()
            self.assertEqual(PendingTest.objects.get().attempts, 1)
            self.accept = True
            send_pending()  # hozirgina urinilgan, besh daqiqa kutadi
            self.assertFalse(self.telegram)
            PendingTest.objects.update(taken_at=None)
            send_pending()
            self.assertEqual(len(self.telegram), 3)
            self.assertFalse(PendingTest.objects.exists())
            send_pending()
            self.assertEqual(len(self.telegram), 3)
