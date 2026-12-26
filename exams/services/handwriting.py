"""Ism yozilgan qismni vaqtincha ajratish."""
import logging
import cv2
import numpy as np

logger = logging.getLogger(__name__)


def student_panel(image):
    """O‘quvchi ma’lumotlari ramkasini topib, perspektivani tekislaydi."""
    h, w = image.shape[:2]
    scale = min(1, 1600 / max(h, w))
    small = cv2.resize(image, None, fx=scale, fy=scale) if scale < 1 else image
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    binary = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                   cv2.THRESH_BINARY_INV, 31, 6)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    sh, sw = gray.shape
    candidates = []
    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        if x > sw * .2 or y > sh * .24 or not .22 < bw/sw < .5 or not .10 < bh/sh < .27:
            continue
        if not 1.15 < bw/bh < 2.3:
            continue
        perimeter = cv2.arcLength(contour, True)
        quad = cv2.approxPolyDP(contour, .025 * perimeter, True)
        if len(quad) != 4 or not cv2.isContourConvex(quad):
            continue
        area = cv2.contourArea(quad)
        if area < bw * bh * .72:
            continue
        candidates.append((area, quad.reshape(4, 2)))
    if not candidates:
        return None
    points = max(candidates, key=lambda item: item[0])[1].astype(np.float32)
    sums = points.sum(axis=1)
    diffs = points[:, 0] - points[:, 1]
    quad = np.float32([points[np.argmin(sums)], points[np.argmax(diffs)],
                       points[np.argmax(sums)], points[np.argmin(diffs)]]) / scale
    target = np.float32([[0, 0], [860, 0], [860, 616], [0, 616]])
    matrix = cv2.getPerspectiveTransform(quad.astype(np.float32), target)
    return cv2.warpPerspective(image, matrix, (860, 616), borderValue=(255, 255, 255))


def oriented_student_panel(image):
    """Varaq yonboshlab yoki teskari tushgan bo‘lsa ham ism ramkasini topadi."""
    panel = student_panel(image)
    if panel is not None:
        return panel
    for rotation in (cv2.ROTATE_90_COUNTERCLOCKWISE, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180):
        panel = student_panel(cv2.rotate(image, rotation))
        if panel is not None:
            return panel
    return None


def temporary_name_crop(image_bytes):
    """Faqat topilgan ism ramkasini vaqtincha yuboradi."""
    import base64
    try:
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return ""
        panel = oriented_student_panel(image)
        if panel is None:
            # Perspektivasi qiyshiq suratlarda tekislangan nusxani ham tekshiramiz.
            from exams.services.photo_normalizer import iter_phone_photo_candidates
            for method, candidate in iter_phone_photo_candidates(image):
                panel = oriented_student_panel(candidate)
                if panel is not None:
                    break
                if method == "phone_frame_with_header":
                    from exams.services.photo_numbers import read_photo_numbers
                    from exams.services.photo_answers import read_first_column_answers
                    numbers = read_photo_numbers(candidate)
                    answers = read_first_column_answers(candidate, 30)
                    if numbers and answers and sum(v in "ABCD" for v in answers.values()) >= 24:
                        h, w = candidate.shape[:2]
                        crop = candidate[int(h * .045):int(h * .15), int(w * .10):int(w * .43)]
                        ok, encoded = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
                        return "data:image/jpeg;base64," + base64.b64encode(encoded).decode("ascii") if ok else ""
        if panel is None:
            return ""
        crop = panel[40:300, 230:820]
        ok, encoded = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return "data:image/jpeg;base64," + base64.b64encode(encoded).decode("ascii") if ok else ""
    except (ValueError, cv2.error):
        logger.exception("Ism yozilgan qismni ajratib bo‘lmadi")
        return ""
