import json
import tempfile
import zipfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from docx import Document

from exams.models import WordNativeTest, WordNativeVariant
from exams.services.test_backup import MANIFEST


def document(text):
    output = BytesIO()
    doc = Document()
    doc.add_paragraph(text)
    doc.save(output)
    return output.getvalue()


def text_of(field):
    with field.open("rb") as source:
        return [p.text for p in Document(BytesIO(source.read())).paragraphs]


@override_settings(ACCOUNTS=True)
class BackupTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = override_settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        create = get_user_model().objects.create_user
        self.a, self.b = create("ali", password="x"), create("vali", password="x")
        self.test = WordNativeTest.objects.create(
            title="6-sinf", owner=self.a, question_count=2, variant_count=2, subject="math",
            source_questions={"1": {"number": "1", "answer": "A"}}, original_file=ContentFile(document("asl"), "asl.docx"))
        for number, key in ((1, {"1": "A", "2": "C"}), (18, {"1": "D", "2": "B"})):
            WordNativeVariant.objects.create(
                native_test=self.test, variant_number=number, student_id_number=number, student_full_name="Ali",
                answer_key=key, answer_rows=[{"question_number": 1, "source_id": "2"}, {"question_number": 2, "source_id": "1"}],
                docx_file=ContentFile(document(f"variant {number}"), f"v{number}.docx"))

    def download(self):
        self.client.force_login(self.a)
        response = self.client.get(f"/api/word-native/tests/{self.test.pk}/backup/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(".testgen", response["Content-Disposition"])
        return response.content

    def restore(self, data, name="fayl.testgen"):
        return self.client.post("/api/word-native/restore-combined-word/", {"word_file": SimpleUploadedFile(name, data)})

    def test_other_account_restores_the_same_test(self):
        data = self.download()
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(f"/api/word-native/tests/{self.test.pk}/backup/").status_code, 404)
        response = self.restore(data)
        self.assertEqual(response.status_code, 201, response.content)
        copy = WordNativeTest.objects.get(pk=response.json()["id"])
        self.assertEqual((copy.owner, copy.title, copy.source_questions), (self.b, "6-sinf", self.test.source_questions))
        self.assertEqual(text_of(copy.original_file), ["asl"])
        fields = ("variant_number", "student_id_number", "student_full_name", "answer_key", "answer_rows")
        self.assertEqual(list(copy.variants.values(*fields)), list(self.test.variants.values(*fields)))
        self.assertEqual([text_of(v.docx_file) for v in copy.variants.all()], [["variant 1"], ["variant 18"]])

    def test_broken_files_are_refused(self):
        data = self.download()

        def edited(change):
            output = BytesIO()
            with zipfile.ZipFile(BytesIO(data)) as source, zipfile.ZipFile(output, "w") as target:
                for name in source.namelist():
                    content = source.read(name)
                    if name == MANIFEST:
                        manifest = json.loads(content)
                        change(manifest)
                        content = json.dumps(manifest)
                    target.writestr(name, content)
            return output.getvalue()

        changes = [
            lambda m: m.pop("test"),
            lambda m: m["variants"].append(m["variants"][0]),
            lambda m: m["variants"][0].update(answer_key=[1]),
            lambda m: m["original"].update(name="../../yomon.py"),
            lambda m: m["variants"][0]["file"]["docx"][0].__setitem__(1, "0" * 64),
        ]
        for change in changes:
            response = self.restore(edited(change))
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.restore(b"PK salom").status_code, 400)
        self.assertEqual(WordNativeTest.objects.count(), 1)

    def test_sheets_are_left_out_and_drawn_again(self):
        from exams.services.test_backup import SHEET, _stored_sheet
        from exams.tests import test_deferred_answers as fixtures
        from exams.web_views.word_native import build_variant_docx
        from exams.services.word_native_zip_builder import _docx_digest
        questions = fixtures.parse_questions(BytesIO(fixtures.doc_bytes(fixtures.plain_doc(2))))
        for variant in self.test.variants.all():
            stream, _ = build_variant_docx("6-sinf", variant.variant_number, questions, True, True, True,
                                           id_number=variant.student_id_number, student_full_name="Ali")
            variant.docx_file.save("v.docx", ContentFile(stream.getvalue()))
        data = self.download()
        with zipfile.ZipFile(BytesIO(data)) as archive:
            manifest = json.loads(archive.read(MANIFEST))
        self.assertEqual([sum(d == SHEET for _, d in v["file"]["docx"]) for v in manifest["variants"]], [1, 1])
        self.assertLess(len(data), 60_000)
        self.client.force_login(self.b)
        copy = WordNativeTest.objects.get(pk=self.restore(data).json()["id"])

        def digests(test):
            result = []
            for variant in test.variants.all():
                with variant.docx_file.open("rb") as source:
                    content = source.read()
                self.assertTrue(_stored_sheet(content))
                result.append(_docx_digest(content))
            return result
        self.assertEqual(digests(copy), digests(self.test))

    def test_old_sheet_design_stays_as_a_picture(self):
        from unittest.mock import patch
        with patch("exams.services.test_backup._sheets_can_be_redrawn", return_value=False):
            data = self.download()
        self.client.force_login(self.b)
        self.assertEqual(self.restore(data).status_code, 201)

    def test_first_version_files_still_open(self):
        import hashlib
        with zipfile.ZipFile(BytesIO(self.download())) as archive:
            manifest, packed = json.loads(archive.read(MANIFEST)), archive.read("parts.bin")
        output, start = BytesIO(), 0
        with zipfile.ZipFile(output, "w") as target:
            for digest, size in manifest.pop("parts"):
                part = packed[start:start + size]
                self.assertEqual(hashlib.sha256(part).hexdigest(), digest)
                target.writestr("parts/" + digest, part)
                start += size
            target.writestr(MANIFEST, json.dumps({**manifest, "version": 1}))
        self.client.force_login(self.b)
        response = self.restore(output.getvalue())
        self.assertEqual(response.status_code, 201, response.content)
        copy = WordNativeTest.objects.get(pk=response.json()["id"])
        self.assertEqual([text_of(v.docx_file) for v in copy.variants.all()], [["variant 1"], ["variant 18"]])
