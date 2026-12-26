"""Tekisga yaqin telefon suratida birinchi javob ustunini topish."""
import cv2
import numpy as np
from .photo_grid import blue_ink, fit_grid, ink_ratios


def read_first_column_answers(image, count=30):
    if not 1 <= count <= 30:
        return None
    height, width = image.shape[:2]
    if max(height, width) > 1600:
        scale = 1600 / max(height, width)
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
    x0, x1 = int(width * .09), int(width * .36)
    y0, y1 = int(height * .22), int(height * .98)
    gray = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    circles = cv2.HoughCircles(
        cv2.medianBlur(gray, 5), cv2.HOUGH_GRADIENT, 1, max(10, width * .02),
        param1=70, param2=16, minRadius=max(5, int(width * .009)),
        maxRadius=max(8, int(width * .018)),
    )
    if circles is None or len(circles[0]) < 60:
        return None
    points = circles[0, :, :2].astype(np.float32)
    points += np.array([x0, y0], np.float32)
    canonical = np.array([(x, y) for y in range(30) for x in range(4)], np.float32)
    seeds = (
        np.array([(width * (left + x * .052), height * (top + y * step))
                  for x, y in canonical], np.float32)
        for left in [.14, .155, .17]
        for top in [.27, .29, .31]
        for step in [.0215, .0225, .0235]
    )
    grid = fit_grid(canonical, points, seeds, width * .018, width * .005, 55, 75, 5)
    if grid is None:
        return None
    mask = blue_ink(image)
    answers = {}
    for index, row in enumerate(grid.reshape(30, 4, 2)[:count]):
        ratios = ink_ratios(mask, row, max(4, int(width * .008)))
        first, second = np.argsort(ratios)[-2:][::-1]
        answers[str(index + 1)] = ("ABCD"[first] if ratios[first] > .12
                                  and ratios[first] - ratios[second] > .09 else "BLANK")
    return answers
