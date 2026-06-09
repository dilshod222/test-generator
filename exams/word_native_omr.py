import cv2
import numpy as np


SHEET_W = 1000
SHEET_H = 1387

ANSWER_LABELS = ["A", "B", "C", "D"]


# ============================================================
# SHEET ALIGNMENT
# ============================================================

def order_points(points):
    points = np.array(points, dtype="float32")

    rect = np.zeros((4, 2), dtype="float32")

    s = points.sum(axis=1)
    rect[0] = points[np.argmin(s)]
    rect[2] = points[np.argmax(s)]

    diff = np.diff(points, axis=1)
    rect[1] = points[np.argmin(diff)]
    rect[3] = points[np.argmax(diff)]

    return rect


def contour_to_quad(contour):
    perimeter = cv2.arcLength(contour, True)

    for epsilon_ratio in [0.01, 0.015, 0.02, 0.03, 0.04, 0.06]:
        approx = cv2.approxPolyDP(contour, epsilon_ratio * perimeter, True)

        if len(approx) == 4:
            return approx.reshape(4, 2)

    rect = cv2.minAreaRect(contour)
    box = cv2.boxPoints(rect)

    return box.reshape(4, 2)


def find_main_sheet_contour(image):
    """
    Javoblar varaqasidagi katta asosiy ramkani topadi.
    """

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    binary = cv2.adaptiveThreshold(
        blur,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        41,
        11,
    )

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))

    closed = cv2.morphologyEx(
        binary,
        cv2.MORPH_CLOSE,
        kernel,
        iterations=2,
    )

    contours, _ = cv2.findContours(
        closed,
        cv2.RETR_LIST,
        cv2.CHAIN_APPROX_SIMPLE,
    )

    if not contours:
        return None

    image_area = image.shape[0] * image.shape[1]
    candidates = []

    for contour in contours:
        area = cv2.contourArea(contour)

        if area < image_area * 0.18:
            continue

        if area > image_area * 0.98:
            continue

        quad = contour_to_quad(contour)
        rect = order_points(quad)

        width_top = np.linalg.norm(rect[1] - rect[0])
        width_bottom = np.linalg.norm(rect[2] - rect[3])
        height_left = np.linalg.norm(rect[3] - rect[0])
        height_right = np.linalg.norm(rect[2] - rect[1])

        width = (width_top + width_bottom) / 2
        height = (height_left + height_right) / 2

        if width <= 0 or height <= 0:
            continue

        aspect = width / height

        # A4 ichki frame taxminiy nisbat.
        if not (0.50 <= aspect <= 0.95):
            continue

        candidates.append((area, rect))

    if not candidates:
        return None

    candidates.sort(key=lambda item: item[0], reverse=True)

    return candidates[0][1]


def fallback_resize_page(image):
    """
    Agar ramka topilmasa, rasmni A4 nisbatda resize qiladi.
    Bu emergency fallback.
    """

    h, w = image.shape[:2]

    target_ratio = SHEET_W / SHEET_H
    current_ratio = w / h

    if current_ratio > target_ratio:
        new_w = int(h * target_ratio)
        x1 = max((w - new_w) // 2, 0)
        cropped = image[:, x1:x1 + new_w]
    else:
        new_h = int(w / target_ratio)
        y1 = max((h - new_h) // 2, 0)
        cropped = image[y1:y1 + new_h, :]

    return cv2.resize(cropped, (SHEET_W, SHEET_H))


def warp_sheet(image):
    """
    Javoblar varaqasini tekis 1000x1387 formatga keltiradi.
    """

    contour = find_main_sheet_contour(image)

    if contour is None:
        return fallback_resize_page(image)

    rect = order_points(contour)

    destination = np.array([
        [0, 0],
        [SHEET_W - 1, 0],
        [SHEET_W - 1, SHEET_H - 1],
        [0, SHEET_H - 1],
    ], dtype="float32")

    matrix = cv2.getPerspectiveTransform(rect, destination)

    warped = cv2.warpPerspective(
        image,
        matrix,
        (SHEET_W, SHEET_H),
    )

    return warped


# ============================================================
# COMMON MARK DETECTION HELPERS
# ============================================================

def dark_ratio_at(gray, center_x, center_y, radius):
    """
    A/B/C/D javob bubble ichidagi qoraygan ulushni hisoblaydi.
    """

    h, w = gray.shape[:2]

    x1 = max(int(center_x - radius), 0)
    y1 = max(int(center_y - radius), 0)
    x2 = min(int(center_x + radius), w - 1)
    y2 = min(int(center_y + radius), h - 1)

    roi = gray[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0

    mask = np.zeros(roi.shape, dtype=np.uint8)

    cv2.circle(
        mask,
        (roi.shape[1] // 2, roi.shape[0] // 2),
        int(radius * 0.78),
        255,
        -1,
    )

    selected = roi[mask == 255]

    if selected.size == 0:
        return 0.0

    dark_pixels = selected < 145

    return float(np.count_nonzero(dark_pixels)) / float(selected.size)


def marker_ratio_at(image, center_x, center_y, radius):
    """
    Variant raqami bubble ichidagi haqiqiy marker ulushini hisoblaydi.

    Muhim:
    - qizil doira va qizil raqam hisobga olinmaydi;
    - ko‘k ruchka, qora ruchka yoki avtomatik to‘q marker olinadi.
    """

    h, w = image.shape[:2]

    x1 = max(int(center_x - radius), 0)
    y1 = max(int(center_y - radius), 0)
    x2 = min(int(center_x + radius), w - 1)
    y2 = min(int(center_y + radius), h - 1)

    roi = image[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0

    circle_mask = np.zeros(roi.shape[:2], dtype=np.uint8)

    cv2.circle(
        circle_mask,
        (roi.shape[1] // 2, roi.shape[0] // 2),
        int(radius * 0.78),
        255,
        -1,
    )

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

    # Ko‘k ruchka yoki avtomatik ko‘k marker.
    blue_mask = cv2.inRange(
        hsv,
        np.array([85, 30, 15]),
        np.array([150, 255, 255]),
    )

    # Qora/to‘q marker.
    dark_mask = cv2.inRange(gray, 0, 80)

    marker_mask = cv2.bitwise_or(blue_mask, dark_mask)
    marker_mask = cv2.bitwise_and(marker_mask, circle_mask)

    circle_pixels = np.count_nonzero(circle_mask)

    if circle_pixels == 0:
        return 0.0

    marker_pixels = np.count_nonzero(marker_mask)

    return float(marker_pixels) / float(circle_pixels)


# ============================================================
# ANSWER DETECTION
# ============================================================

def detect_answer_from_ratios(ratios, fill_threshold):
    """
    Javobni aniqlash:
    - aniq bitta javob bo‘lsa: A/B/C/D;
    - juda sust signal bo‘lsa: BLANK;
    - ikkita javob deyarli bir xil kuchli bo‘lsa: MULTIPLE.

    Bu eski stabil logikaga yaqin.
    """

    if not ratios:
        return "BLANK"

    sorted_items = sorted(
        ratios.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    best_label, best_ratio = sorted_items[0]
    _, second_ratio = sorted_items[1]

    blank_cutoff = max(fill_threshold, 0.36)

    if best_ratio < blank_cutoff:
        return "BLANK"

    weak_second_cutoff = max(fill_threshold * 0.80, 0.22)

    if second_ratio < weak_second_cutoff:
        return best_label

    if (best_ratio - second_ratio) >= 0.14:
        return best_label

    if second_ratio > 0 and best_ratio >= second_ratio * 1.55:
        return best_label

    if best_ratio < 0.50 and (best_ratio - second_ratio) < 0.12:
        return "BLANK"

    return "MULTIPLE"


def make_answer_sheet_columns(question_count, column_size=30, max_columns=2):
    numbers = list(range(1, question_count + 1))
    columns = []

    for start in range(0, len(numbers), column_size):
        columns.append(numbers[start:start + column_size])

    if len(columns) > max_columns:
        first_columns = columns[:max_columns - 1]
        last_column = []

        for extra_column in columns[max_columns - 1:]:
            last_column.extend(extra_column)

        columns = first_columns + [last_column]

    return columns


def answer_bubble_centers(question_count):
    """
    Hozirgi titul varaq layouti uchun A/B/C/D bubble markazlari.
    views.py ichidagi build_answer_sheet_pdf() bilan mos.
    """

    centers = {}

    # ReportLab A4 points
    page_width = 595.2756
    page_height = 841.8898

    margin = 26
    top = page_height - 24
    sheet_top = top - 34
    sheet_bottom = 24

    sheet_height = sheet_top - sheet_bottom
    main_width = page_width - margin * 2

    left_width = main_width * 0.72

    top_blank_h = 18
    instruction_height = 24

    answer_area_top = sheet_top - top_blank_h
    answer_area_bottom = sheet_bottom + instruction_height
    answer_area_height = answer_area_top - answer_area_bottom

    columns = make_answer_sheet_columns(
        question_count=question_count,
        column_size=30,
        max_columns=2,
    )

    if not columns:
        columns = [[]]

    col_count = len(columns)
    col_width = left_width / col_count

    for col_index, column_numbers in enumerate(columns):
        col_x = col_index * col_width

        row_count = max(len(column_numbers), 1)
        available_height = answer_area_height - 10
        row_gap = min(18, available_height / row_count)

        start_y = answer_area_top - 15

        for row_index, question_number in enumerate(column_numbers):
            y_pdf = start_y - row_index * row_gap

            bubble_start_x = col_x + 36
            bubble_gap = 22

            centers[question_number] = {}

            for answer_index, label in enumerate(ANSWER_LABELS):
                x_pdf = margin + bubble_start_x + bubble_gap * answer_index

                x_norm = (x_pdf - margin) / main_width
                y_norm = (sheet_top - y_pdf) / sheet_height

                centers[question_number][label] = (
                    x_norm * SHEET_W,
                    y_norm * SHEET_H,
                )

    return centers


def detect_answers(gray, question_count, fill_threshold):
    centers = answer_bubble_centers(question_count)

    detected_answers = {}
    raw_ratios = {}

    for question_number in range(1, question_count + 1):
        ratios = {}

        for label in ANSWER_LABELS:
            x, y = centers[question_number][label]

            ratios[label] = dark_ratio_at(
                gray=gray,
                center_x=x,
                center_y=y,
                radius=13,
            )

        detected = detect_answer_from_ratios(
            ratios=ratios,
            fill_threshold=fill_threshold,
        )

        detected_answers[str(question_number)] = detected
        raw_ratios[str(question_number)] = ratios

    return detected_answers, raw_ratios


# ============================================================
# VARIANT NUMBER DETECTION
# ============================================================

def variant_digit_centers_current_layout():
    """
    Hozirgi titul varaq layoutidagi variant raqami bubble markazlari.

    Bu funksiya Hough/circle detection ishlatmaydi.
    Sabab: titul varaqni o‘zimiz chizamiz, koordinatalar doimiy.
    """

    page_width = 595.2756
    page_height = 841.8898

    margin = 26
    top = page_height - 24
    sheet_top = top - 34
    sheet_bottom = 24

    sheet_height = sheet_top - sheet_bottom
    main_width = page_width - margin * 2

    left_width = main_width * 0.72
    right_width = main_width * 0.28

    rx = margin + left_width
    rw = right_width

    top_blank_h = 18
    variant_top = sheet_top - top_blank_h

    # Bu qiymat views.py ichidagi build_answer_sheet_pdf() bilan bir xil bo‘lishi kerak.
    variant_section_height = 305
    variant_bottom = variant_top - variant_section_height

    grid_left = rx + 12
    grid_right = rx + rw - 12
    grid_width = grid_right - grid_left
    digit_col_width = grid_width / 3

    grid_top = variant_top - 42
    header_y = grid_top - 18

    row_start_y = header_y - 16
    row_gap = 18

    centers = {
        "hundreds": {},
        "tens": {},
        "ones": {},
    }

    places = ["hundreds", "tens", "ones"]

    for col_index, place in enumerate(places):
        x_pdf = grid_left + digit_col_width * (col_index + 0.5)

        for digit in range(10):
            y_pdf = row_start_y - digit * row_gap

            x_norm = (x_pdf - margin) / main_width
            y_norm = (sheet_top - y_pdf) / sheet_height

            centers[place][digit] = (
                x_norm * SHEET_W,
                y_norm * SHEET_H,
            )

    return centers


def detect_digit_by_centers(warped, centers_for_place):
    ratios = {}

    for digit, (x, y) in centers_for_place.items():
        ratios[digit] = marker_ratio_at(
            image=warped,
            center_x=x,
            center_y=y,
            radius=14,
        )

    sorted_items = sorted(
        ratios.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    best_digit, best_ratio = sorted_items[0]
    _, second_ratio = sorted_items[1]

    # Marker aniq bo‘lishi kerak.
    # Qizil doira/raqamlar marker_ratio_at() orqali deyarli hisobga olinmaydi.
    if best_ratio >= 0.09 and best_ratio >= second_ratio * 1.30:
        return best_digit, ratios

    if best_ratio >= 0.15:
        return best_digit, ratios

    return None, ratios


def detect_variant_number(warped, gray, fill_threshold):
    """
    Variant raqamini hozirgi layout fixed center orqali o‘qiydi.

    Ishlaydi:
    - avtomatik bo‘yalgan 001/002/...
    - o‘quvchi ko‘k ruchka bilan qo‘lda bo‘yagan variant
    - o‘quvchi qora ruchka bilan qo‘lda bo‘yagan variant

    Ishlatilmaydi:
    - Hough circle grid
    - eski fixed fallback
    """

    centers = variant_digit_centers_current_layout()

    digits = []
    raw_ratios = {}

    for place in ["hundreds", "tens", "ones"]:
        digit, ratios = detect_digit_by_centers(
            warped=warped,
            centers_for_place=centers[place],
        )

        raw_ratios[place] = ratios
        digits.append(digit)

    if any(digit is None for digit in digits):
        return None, {
            "method": "fixed_current_layout_variant_detection_failed",
            "digits": digits,
            "raw_ratios": raw_ratios,
        }

    variant_number = digits[0] * 100 + digits[1] * 10 + digits[2]

    return variant_number, {
        "method": "fixed_current_layout_variant_detection",
        "digits": digits,
        "variant_number": variant_number,
        "raw_ratios": raw_ratios,
    }


# ============================================================
# MAIN PROCESSOR
# ============================================================

def process_answer_sheet_image_bytes(image_bytes, question_count, fill_threshold=0.28):
    np_array = np.frombuffer(image_bytes, np.uint8)

    image = cv2.imdecode(np_array, cv2.IMREAD_COLOR)

    if image is None:
        raise ValueError("Rasmni o‘qib bo‘lmadi.")

    warped = warp_sheet(image)

    gray = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)

    variant_number, variant_raw = detect_variant_number(
        warped=warped,
        gray=gray,
        fill_threshold=fill_threshold,
    )

    detected_answers, answer_raw = detect_answers(
        gray=gray,
        question_count=question_count,
        fill_threshold=fill_threshold,
    )

    return {
        "variant_number": variant_number,
        "detected_answers": detected_answers,
        "variant_raw": variant_raw,
        "answer_raw": answer_raw,
    }