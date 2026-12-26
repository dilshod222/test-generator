from unittest.mock import patch
from django.test import TestCase
from django.urls import reverse
import cv2
import numpy as np

from exams.models import WordNativeTest, WordNativeScanSession, WordNativeScanResult
from exams.services.handwriting import temporary_name_crop


class ScanNameTests(TestCase):
    def test_edit_persists_and_clears_review(self):
        test = WordNativeTest.objects.create(title="Test")
        session = WordNativeScanSession.objects.create(native_test=test)
        result = WordNativeScanResult.objects.create(session=session, file_name="photo.jpg")
        url = reverse("api_word_native_scan_name", args=[result.pk])
        response = self.client.patch(url, {
            "student_first_name": "Ali", "student_family_name": "Valiyev"
        }, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        result.refresh_from_db()
        self.assertEqual(result.student_first_name, "Ali")
        self.assertEqual(result.student_family_name, "Valiyev")
        self.assertFalse(result.student_name_needs_review)

    def test_crop_requires_student_panel(self):
        _, encoded = cv2.imencode(".png", np.full((1280, 960, 3), 255, np.uint8))
        self.assertEqual(temporary_name_crop(encoded.tobytes()), "")

    def test_rotated_panel_is_found(self):
        from exams.services.handwriting import oriented_student_panel
        image = np.full((1494, 1053, 3), 255, np.uint8)
        cv2.rectangle(image, (22, 18), (452, 326), (40, 40, 220), 3)
        rotated = cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        self.assertIsNotNone(oriented_student_panel(rotated))

    def test_full_name_edit(self):
        test = WordNativeTest.objects.create(title="Test")
        session = WordNativeScanSession.objects.create(native_test=test)
        result = WordNativeScanResult.objects.create(session=session, file_name="photo.jpg")
        url = reverse("api_word_native_scan_name", args=[result.pk])
        response = self.client.patch(url, {"student_full_name": "Mahmudjonov Umar Ali o‘g‘li"}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        result.refresh_from_db()
        self.assertEqual(result.student_family_name, "Mahmudjonov")
        self.assertEqual(result.student_first_name, "Umar Ali o‘g‘li")
        self.assertFalse(result.student_name_needs_review)
        self.assertNotIn("student_name_preview", response.data)

    @patch("exams.services.word_answer_keys.test_key_ready", return_value=True)
    @patch("api.views.run_omr_in_parallel", return_value=[({"quality_warning": "Sinov", "detected_answers": {}}, None)])
    @patch("exams.services.handwriting.temporary_name_crop", return_value="data:image/jpeg;base64,AA==")
    def test_crop_is_only_in_upload_response(self, *_):
        from django.core.files.uploadedfile import SimpleUploadedFile
        test = WordNativeTest.objects.create(title="Test")
        url = reverse("api_word_native_check", args=[test.pk])
        response = self.client.post(url, {"scan_file": SimpleUploadedFile("photo.png", b"test", content_type="image/png")})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["results"][0]["student_name_preview"], "data:image/jpeg;base64,AA==")
        session = WordNativeScanSession.objects.get(pk=response.data["id"])
        self.assertFalse(session.upload_file)
        saved = WordNativeScanResult.objects.get(session=session)
        self.assertFalse(hasattr(saved, "student_name_preview"))
        refreshed = self.client.get(reverse("api_word_native_scan_session", args=[session.pk]))
        self.assertNotIn("student_name_preview", refreshed.data["results"][0])
