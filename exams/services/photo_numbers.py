"""Telefon suratidagi ID va variant kataklarini alohida aniqlash."""
import cv2
import numpy as np
from .photo_grid import blue_ink, fit_grid, ink_ratios


def read_photo_numbers(image):
    height, width = image.shape[:2]
    if max(height, width) > 1600:
        scale = 1600 / max(height, width)
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        height, width = image.shape[:2]
    x0 = int(width * .45)
    gray = cv2.cvtColor(image[:int(height * .27), x0:], cv2.COLOR_BGR2GRAY)
    circles = cv2.HoughCircles(
        cv2.medianBlur(gray, 5), cv2.HOUGH_GRADIENT, 1, max(10, width * .018),
        param1=70, param2=20, minRadius=max(5, int(width * .008)),
        maxRadius=max(8, int(width * .018)),
    )
    if circles is None or len(circles[0]) < 35:
        return None
    points = circles[0, :, :2].astype(np.float32)
    points[:, 0] += x0
    rows = [0, 1, 2, 3, 5.5, 6.5, 7.5]
    canonical = np.array([(x, y) for y in rows for x in range(10)], np.float32)
    seeds = (
        np.array([(width * (left + x * .038), height * (top + y * step))
                  for x, y in canonical], np.float32)
        for top in [.05, .065, .08, .095]
        for step in [.018, .021, .024]
        for left in [.53, .55, .57]
    )
    grid = fit_grid(canonical, points, seeds, width * .014, width * .005, 25, 40, 4)
    if grid is None:
        return None
    mask = blue_ink(image)
    digits = []
    for row in grid.reshape(7, 10, 2):
        ratios = ink_ratios(mask, row, max(4, int(width * .008)))
        first, second = np.argsort(ratios)[-2:][::-1]
        if ratios[first] <= .24 or ratios[first] - ratios[second] <= .15:
            return None
        digits.append(int(first))
    return {"id_number": int("".join(map(str, digits[:4]))),
            "variant_number": int("".join(map(str, digits[4:])))}
