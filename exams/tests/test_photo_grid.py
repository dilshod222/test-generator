from unittest.mock import patch
from django.test import SimpleTestCase
import numpy as np

from exams.services.photo_grid import blue_ink, ink_ratios, fit_grid


class PhotoGridTests(SimpleTestCase):
    def test_fit_grid_with_missing_circle(self):
        canonical = np.array([(x, y) for y in range(7) for x in range(10)], np.float32)
        expected = canonical * [30, 24] + [500, 100]
        points = np.delete(expected, 12, axis=0).astype(np.float32)
        result = fit_grid(canonical, points, [expected.astype(np.float32)], 8, 3, 25, 40, 4)
        self.assertIsNotNone(result)
        np.testing.assert_allclose(result, expected, atol=1)

    def test_red_print_is_not_blue_ink(self):
        image = np.full((20, 20, 3), 255, np.uint8)
        image[5:10, 5:10] = (200, 30, 20)
        image[10:15, 5:10] = (20, 30, 200)
        mask = blue_ink(image)
        self.assertEqual(mask[7, 7], 1)
        self.assertEqual(mask[12, 7], 0)
        self.assertGreater(ink_ratios(mask, [(7, 7)], 1)[0], 0)

