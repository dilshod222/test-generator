import hashlib
import hmac
import json
import time
from io import BytesIO
from zipfile import ZipFile
from unittest.mock import patch
from urllib.parse import urlencode

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from docx import Document

from .models import MiniTest
from .service import authenticated_user


def signed_data(user=123):
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user}, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", b"test-token", hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def source_document():
    doc = Document()
    table = doc.add_table(rows=1, cols=7)
    for cell, value in zip(table.rows[0].cells, ["№", "Savol", "A", "B", "C", "D", "Javob"]):
        cell.text = value
    for n in range(1, 4):
        for cell, value in zip(table.add_row().cells, [str(n), f"Savol {n}", "1", "2", "3", "4", ""]):
            cell.text = value
    stream = BytesIO()
    doc.save(stream)
    return stream.getvalue()


class MiniAppTests(TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "test-token", "TELEGRAM_ALLOWED_IDS": "123"})
        env.start()
        self.addCleanup(env.stop)
        from django.contrib.auth import get_user_model
        from .models import AllowedUser
        AllowedUser.objects.create(user_id=123, account=get_user_model().objects.create_user("ali"))
        # Telegram manzillari cheklovni yoqadi, keyingi testga o'tmasin.
        from exams.scope import unchanged
        guard = unchanged()
        guard.__enter__()
        self.addCleanup(guard.__exit__, None, None, None)
        self.header = {"HTTP_X_TELEGRAM_INIT_DATA": signed_data()}

    def test_authentication(self):
        self.assertEqual(authenticated_user(signed_data()), 123)
        with self.assertRaises(ValueError):
            authenticated_user(signed_data(456))
        self.assertEqual(self.client.post("/telegram/tests/").status_code, 403)

    @patch("telegram_app.chat.bot_call")
    def test_chat_menu_and_file_button(self, bot):
        from .chat import handle
        message = {"chat": {"id": 123, "type": "private"},
                   "from": {"id": 123}, "text": "/menu"}
        handle({"message": message})
        self.assertEqual(bot.call_args.args[1]["reply_markup"]["keyboard"][0][0]["text"], "Test yaratish")
        message["text"] = "Test yaratish"
        handle({"message": message})
        from .models import ChatState
        self.assertEqual(ChatState.objects.get(owner_id=123).data["step"], "file")
        handle({"callback_query": {"id": "test", "from": {"id": 123},
                                  "message": message, "data": "create"}})
        self.assertEqual(ChatState.objects.get(owner_id=123).data["step"], "file")

    @patch("telegram_app.views.bot_call")
    def test_generate_and_check(self, send):
        response = self.client.post("/telegram/generate/", {
            "file": SimpleUploadedFile("source.docx", source_document()), "title": "6-sinf",
            "monitoring": "5-monitoring", "variants": "2", "count": "3",
            "answers": json.dumps({"1": "A", "2": "B", "3": "C"}), "format": "docx",
        }, **self.header)
        self.assertEqual(response.status_code, 200, response.content)
        record = MiniTest.objects.get(pk=response.json()["id"])
        self.assertEqual(send.call_count, 3)
        key = {n: row["answer"] for n, row in record.mapping["1"].items()}
        result = self.client.post("/telegram/check/", {
            "test_id": record.pk, "variant": "1", "answers": json.dumps(key),
        }, **self.header)
        self.assertEqual(result.json()["correct"], 3)

    @patch("exams.services.handwriting.temporary_name_crop", return_value="")
    @patch("exams.services.word_native_omr.process_answer_sheet_image_bytes")
    def test_archive_check(self, omr, crop):
        omr.return_value = {"variant_number": 1, "id_number": 12,
                            "detected_answers": {"1": "A", "2": "D"}}
        record = MiniTest.objects.create(owner_id=123, title="Test",
                                         mapping={"1": {"1": {"answer": "A"}, "2": {"answer": "B"}}})
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("folder/sheet.jpg", b"image")
            archive.writestr("notes.txt", b"ignore")
        response = self.client.post("/telegram/check/", {
            "test_id": record.pk,
            "files": SimpleUploadedFile("answers.zip", stream.getvalue()),
        }, **self.header)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["results"][0]["correct"], 1)
        self.assertEqual(response.json()["results"][0]["variant"], "1")

    def test_archive_rejects_other_owner(self):
        record = MiniTest.objects.create(owner_id=456, title="Private", mapping={})
        response = self.client.post("/telegram/check/", {"test_id": record.pk}, **self.header)
        self.assertEqual(response.status_code, 400)

    def test_preview_numbered_paragraphs_without_tables(self):
        doc = Document()
        doc.add_paragraph("1. Hisoblang: 2 + 2")
        for label, value in zip("ABCD", ("4", "3", "2", "1")):
            doc.add_paragraph(f"{label}) {value}")
        doc.add_paragraph("Javoblar")
        table = doc.add_table(rows=2, cols=2)
        for row, values in zip(table.rows, (("Savol", "Javob"), ("1", "A"))):
            for cell, value in zip(row.cells, values):
                cell.text = value
        stream = BytesIO()
        doc.save(stream)
        response = self.client.post("/telegram/preview/", {
            "file": SimpleUploadedFile("test.docx", stream.getvalue()),
        }, **self.header)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["questions"][0]["answer"], "A")
