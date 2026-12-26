import hashlib
import hmac
import json
import time
from unittest.mock import patch
from urllib.parse import urlencode

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from exams.tests.test_deferred_answers import doc_bytes, plain_doc
from .models import MiniTest
from .service import authenticated_user


def signed_data(user=123):
    fields = {"auth_date": str(int(time.time())), "user": json.dumps({"id": user}, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", b"test-token", hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class MiniAppTests(TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "test-token",
                                       "TELEGRAM_ALLOWED_IDS": "123"})
        env.start()
        self.addCleanup(env.stop)
        self.header = {"HTTP_X_TELEGRAM_INIT_DATA": signed_data()}

    def test_signed_user_and_rejection(self):
        self.assertEqual(authenticated_user(signed_data()), 123)
        with self.assertRaises(ValueError):
            authenticated_user(signed_data(456))
        with self.assertRaises(ValueError):
            authenticated_user(signed_data() + "&extra=1")
        self.assertEqual(self.client.post("/telegram/tests/").status_code, 403)

    @patch("telegram_app.views.bot_call")
    def test_generate_and_check_without_saving_files(self, send):
        source = SimpleUploadedFile("source.docx", doc_bytes(plain_doc(3)))
        response = self.client.post("/telegram/generate/", {
            "file": source, "title": "5-monitoring", "variants": "2", "count": "3",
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
        self.assertEqual(set(record.mapping["1"]["1"]), {"source", "answer", "options"})
