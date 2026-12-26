import cv2
import numpy as np
from reportlab.lib.pagesizes import A4


ANSWER_OPTIONS = ["A", "B", "C", "D"]


def make_answer_sheet_columns(question_count, column_size=30):
    numbers = list(range(1, question_count + 1))
    columns = []

    for start in range(0, question_count, column_size):
        columns.append(numbers[start:start + column_size])

    return columns


def get_answer_sheet_layout(question_count):
    """
    Bu funksiya ReportLab answer sheet layoutidagi koordinatalarni qayta hisoblaydi.
    Muhim: bu koordinatalar views.py ichidagi build_answer_sheet_pdf() bilan mos bo‘lishi kerak.
    """

    page_width, page_height = A4

    margin = 28
    top = page_height - 28
    bottom = 28

    sheet_top = top - 38
    sheet_bottom = bottom
    sheet_height = sheet_top - sheet_bottom

    left_x = margin
    right_x = page_width - margin
    main_width = right_x - left_x

    left_width = main_width * 0.72
    right_width = main_width * 0.28

    left_zone_x = left_x
    right_zone_x = left_x + left_width

    # ANSWER BUBBLES
    columns = make_answer_sheet_columns(question_count, column_size=30)
    if not columns:
        columns = [[]]

    col_count = len(columns)
    col_width = left_width / col_count

    header_height = 20
    instruction_height = 26
    answer_area_top = sheet_top
    answer_area_bottom = sheet_bottom + instruction_height
    answer_area_height = answer_area_top - answer_area_bottom

    answer_bubbles = {}

    for col_index, column_numbers in enumerate(columns):
        col_x = left_zone_x + col_index * col_width

        row_count = max(len(column_numbers), 1)
        available_height = answer_area_height - header_height - 8
        row_gap = min(18, available_height / row_count)

        start_y = answer_area_top - header_height - 13

        for row_index, number in enumerate(column_numbers):
            y = start_y - row_index * row_gap

            bubble_start_x = col_x + 38
            bubble_gap = 20

            answer_bubbles[number] = {
                "A": (bubble_start_x, y),
                "B": (bubble_start_x + bubble_gap, y),
                "C": (bubble_start_x + bubble_gap * 2, y),
                "D": (bubble_start_x + bubble_gap * 3, y),
            }

    # VARIANT BUBBLES
    rx = right_zone_x
    rw = right_width
    right_padding = 8

    variant_section_height = 270
    variant_top = sheet_top
    variant_bottom = sheet_top - variant_section_height

    grid_top = variant_top - 38
    grid_left = rx + right_padding
    grid_right = rx + rw - right_padding
    grid_width = grid_right - grid_left
    digit_col_width = grid_width / 3

    header_y = grid_top - 18

    row_start_y = header_y - 17
    row_gap = 14.8

    variant_bubbles = {
        "hundreds": {},
        "tens": {},
        "ones": {},
    }

    for digit in range(10):
        y = row_start_y - digit * row_gap

        variant_bubbles["hundreds"][digit] = (grid_left + digit_col_width * 0.5, y)
        variant_bubbles["tens"][digit] = (grid_left + digit_col_width * 1.5, y)
        variant_bubbles["ones"][digit] = (grid_left + digit_col_width * 2.5, y)

    return {
        "page_width": page_width,
        "page_height": page_height,
        "answer_bubbles": answer_bubbles,
        "variant_bubbles": variant_bubbles,
    }


def pdf_point_to_image_xy(x_pt, y_pt, image_width, image_height, page_width, page_height):
    """
    ReportLab koordinatasi: origin past-chap.
    OpenCV koordinatasi: origin yuqori-chap.
    """
    x_px = int((x_pt / page_width) * image_width)
    y_px = int(((page_height - y_pt) / page_height) * image_height)

    return x_px, y_px


def load_and_prepare_image(image_path):
    image = cv2.imread(image_path)

    if image is None:
        raise ValueError("Rasmni o‘qib bo‘lmadi. JPG yoki PNG formatda yuklang.")

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Kontrastni biroz kuchaytirish
    gray = cv2.GaussianBlur(gray, (3, 3), 0)

    # Qora/bo‘yalgan joylarni ajratish
    thresholded = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        31,
        10
    )

    return image, gray, thresholded


def measure_bubble_fill(thresholded_image, center_x, center_y, radius_px=8):
    h, w = thresholded_image.shape[:2]

    x1 = max(center_x - radius_px, 0)
    y1 = max(center_y - radius_px, 0)
    x2 = min(center_x + radius_px, w - 1)
    y2 = min(center_y + radius_px, h - 1)

    roi = thresholded_image[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0

    mask = np.zeros_like(roi, dtype=np.uint8)

    cx = roi.shape[1] // 2
    cy = roi.shape[0] // 2

    # Border chizig‘ini emas, ichki bo‘yalgan joyni o‘qish uchun radiusni kichikroq qilamiz.
    inner_radius = max(int(radius_px * 0.65), 4)

    cv2.circle(mask, (cx, cy), inner_radius, 255, -1)

    dark_pixels = cv2.countNonZero(cv2.bitwise_and(roi, roi, mask=mask))
    total_pixels = cv2.countNonZero(mask)

    if total_pixels == 0:
        return 0.0

    return dark_pixels / total_pixels


def detect_marked_choice(scores, min_fill=0.22, multiple_gap=0.08):
    """
    scores: {"A": 0.1, "B": 0.6, ...}

    Natijalar:
    - "A" / "B" / "C" / "D"
    - "blank"
    - "multiple"
    """

    sorted_items = sorted(scores.items(), key=lambda item: item[1], reverse=True)

    best_label, best_score = sorted_items[0]
    second_label, second_score = sorted_items[1]

    if best_score < min_fill:
        return "blank"

    if second_score >= min_fill and (best_score - second_score) < multiple_gap:
        return "multiple"

    return best_label


def detect_digit(scores, min_fill=0.22, multiple_gap=0.08):
    sorted_items = sorted(scores.items(), key=lambda item: item[1], reverse=True)

    best_digit, best_score = sorted_items[0]
    second_digit, second_score = sorted_items[1]

    if best_score < min_fill:
        return None

    if second_score >= min_fill and (best_score - second_score) < multiple_gap:
        return "multiple"

    return best_digit


def scan_answer_sheet_image(image_path, question_count):
    image, gray, thresholded = load_and_prepare_image(image_path)

    image_height, image_width = thresholded.shape[:2]

    layout = get_answer_sheet_layout(question_count)

    page_width = layout["page_width"]
    page_height = layout["page_height"]

    answer_bubbles = layout["answer_bubbles"]
    variant_bubbles = layout["variant_bubbles"]

    # Radiusni rasm o‘lchamiga moslaymiz
    radius_px = max(int(image_width * 0.010), 7)

    # 1. Variant raqamini o‘qish
    variant_digits_result = {}
    variant_raw_scores = {}

    for place_name, digits in variant_bubbles.items():
        digit_scores = {}

        for digit, (x_pt, y_pt) in digits.items():
            x_px, y_px = pdf_point_to_image_xy(
                x_pt,
                y_pt,
                image_width,
                image_height,
                page_width,
                page_height
            )

            fill_ratio = measure_bubble_fill(
                thresholded,
                x_px,
                y_px,
                radius_px=radius_px
            )

            digit_scores[digit] = fill_ratio

        detected_digit = detect_digit(digit_scores)

        variant_digits_result[place_name] = detected_digit
        variant_raw_scores[place_name] = digit_scores

    if (
        isinstance(variant_digits_result["hundreds"], int)
        and isinstance(variant_digits_result["tens"], int)
        and isinstance(variant_digits_result["ones"], int)
    ):
        variant_number = (
            variant_digits_result["hundreds"] * 100
            + variant_digits_result["tens"] * 10
            + variant_digits_result["ones"]
        )
    else:
        variant_number = None

    # 2. Javoblarni o‘qish
    answers = {}
    raw_scores = {}

    for question_number, options in answer_bubbles.items():
        option_scores = {}

        for option_label, (x_pt, y_pt) in options.items():
            x_px, y_px = pdf_point_to_image_xy(
                x_pt,
                y_pt,
                image_width,
                image_height,
                page_width,
                page_height
            )

            fill_ratio = measure_bubble_fill(
                thresholded,
                x_px,
                y_px,
                radius_px=radius_px
            )

            option_scores[option_label] = fill_ratio

        detected_answer = detect_marked_choice(option_scores)

        answers[question_number] = detected_answer
        raw_scores[question_number] = option_scores

    return {
        "variant_number": variant_number,
        "variant_digits": variant_digits_result,
        "variant_raw_scores": variant_raw_scores,
        "answers": answers,
        "raw_scores": raw_scores,
        "image_width": image_width,
        "image_height": image_height,
    }