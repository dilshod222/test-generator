"""Suratdagi kataklar panjarasini topish."""
import cv2
import numpy as np


def fit_grid(canonical, points, seeds, tolerance, precision, min_matches, min_score, iterations):
    """Taxminiy panjarani topilgan doiralar bilan moslaydi."""
    best = None
    for initial in seeds:
        predicted = initial.astype(np.float32)
        matrix = None
        for _ in range(iterations):
            distances = ((predicted[:, None, :] - points[None, :, :]) ** 2).sum(2)
            indices = distances.argmin(1)
            valid = distances[np.arange(len(predicted)), indices] < tolerance ** 2
            if valid.sum() < min_matches:
                matrix = None
                break
            matrix, _ = cv2.estimateAffine2D(
                canonical[valid], points[indices[valid]], method=cv2.RANSAC,
                ransacReprojThreshold=precision,
            )
            if matrix is None:
                break
            predicted = cv2.transform(canonical[None], matrix)[0]
        if matrix is None:
            continue
        distances = ((predicted[:, None, :] - points[None, :, :]) ** 2).sum(2).min(1)
        score = (distances < precision ** 2).sum() - np.minimum(distances / precision ** 2, 1).sum() * .08
        if best is None or score > best[0]:
            best = score, predicted
    return best[1] if best is not None and best[0] >= min_score else None


def blue_ink(image):
    b, g, r = cv2.split(image.astype(np.int16))
    return ((b - r > 0) & (r < 190) & (g < 185)).astype(np.uint8)


def ink_ratios(mask, row, radius):
    height, width = mask.shape
    ratios = []
    for x, y in row:
        x, y = round(float(x)), round(float(y))
        patch = mask[max(0, y-radius):min(height, y+radius+1),
                     max(0, x-radius):min(width, x+radius+1)]
        ratios.append(float(patch.mean()) if patch.size else 0)
    return ratios
