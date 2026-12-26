"""Run with unittest; set OMR_REGRESSION_IMAGE for the supplied real scan."""
import os
import unittest
from pathlib import Path

import cv2
import numpy as np

from exams.services import word_native_omr as omr


class PanelLayoutTests(unittest.TestCase):
    def test_close_panels_stay_separate(self):
        mask = np.zeros((1500, 1100), dtype=np.uint8)
        for left in (35, 372, 709):
            cv2.rectangle(mask, (left, 370), (left + 330, 1460), 255, 2)
        cv2.rectangle(mask, (480, 40), (1040, 345), 255, 2)
        image = np.full((1500, 1100, 3), 255, dtype=np.uint8)
        image[mask > 0] = (70, 70, 230)
        layout = omr.detect_v9_layout_boxes_from_red_mask(image)
        self.assertIsNotNone(layout)
        self.assertEqual(len(layout['answer_boxes']), 3)
        self.assertLess(layout['answer_boxes'][0]['x'], 40)

    def test_single_right_panel_is_not_treated_as_first_panel(self):
        mask = np.zeros((1500, 1100), dtype=np.uint8)
        cv2.rectangle(mask, (709, 370), (1039, 1460), 255, 2)
        cv2.rectangle(mask, (480, 40), (1040, 345), 255, 2)
        self.assertIsNone(omr._layout_from_red_contours(mask))


@unittest.skipUnless(os.environ.get('OMR_REGRESSION_IMAGE'), 'Set OMR_REGRESSION_IMAGE to run real-scan regression tests')
class RealScanTests(unittest.TestCase):
    expected = dict(enumerate('CCCDDDABBBCCABDDCABDCDABBACABC', 1))

    @classmethod
    def setUpClass(cls):
        cls.image = cv2.imdecode(np.frombuffer(Path(os.environ['OMR_REGRESSION_IMAGE']).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        assert cls.image is not None

    def read(self, image, extension='.png'):
        ok, data = cv2.imencode(extension, image)
        self.assertTrue(ok)
        return omr.process_answer_sheet_image_bytes(data.tobytes(), 30)

    def assert_answers(self, image, extension='.png'):
        result = self.read(image, extension)
        self.assertEqual(result['variant_number'], 2)
        self.assertEqual(result['id_number'], 2)
        self.assertEqual(result['detected_answers'], {str(k): v for k, v in self.expected.items()})

    def test_original_scan(self):
        self.assert_answers(self.image)

    def test_jpeg_scan(self):
        self.assert_answers(self.image, '.jpg')

    def test_smaller_scan(self):
        self.assert_answers(cv2.resize(self.image, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA))

    def test_small_rotation(self):
        h, w = self.image.shape[:2]
        for angle in (-0.5, 0.5):
            with self.subTest(angle=angle):
                transform = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1)
                image = cv2.warpAffine(self.image, transform, (w, h), borderValue=(255, 255, 255))
                self.assert_answers(image)

    def test_blank_answers_remain_blank(self):
        image = self.image.copy()
        h = image.shape[0]
        cache = omr.build_marker_cache(image)
        # Remove student ink below the header, preserving the red form.
        mask = cache['marker_mask'] > 0
        mask[:int(h * .27)] = False
        image[mask] = (255, 255, 255)
        result = self.read(image)
        self.assertEqual(set(result['detected_answers'].values()), {'BLANK'})

    def test_two_marks_are_multiple(self):
        # Real image proportions from the first A bubble (the existing mark is C).
        image = self.image.copy()
        h, w = image.shape[:2]
        cv2.circle(image, (round(w * .154), round(h * .295)), round(w * .011), (90, 35, 20), -1)
        result = self.read(image)
        self.assertEqual(result['detected_answers']['1'], 'MULTIPLE')
        self.assertEqual({k: v for k, v in result['detected_answers'].items() if k != '1'},
                         {str(k): v for k, v in self.expected.items() if k != 1})


if __name__ == '__main__':
    unittest.main()
