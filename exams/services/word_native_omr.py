import cv2
import numpy as np


SHEET_W = 1000
SHEET_H = 1387

ANSWER_LABELS = ["A", "B", "C", "D"]
SCANNER_VERSION = "v25_strict_answers_and_crossouts"

# Virtual reference size used by exams.views.build_answer_sheet_pdf() V9 layout.
V_W = 1053.0
V_H = 1494.0
TARGET_RATIO = SHEET_W / SHEET_H


def _safe_int(value, default=90):
    try:
        return int(value)
    except Exception:
        return default


# ============================================================
# FAST A4 NORMALIZATION
# ============================================================

def resize_for_speed(image, max_side=2200):
    """
    Large scanner images are resized before crop/scan. Bubble reading does not need
    4000+ px images; fixed normalization to 1000x1387 happens afterwards.
    """
    h, w = image.shape[:2]
    longest = max(h, w)

    if longest <= max_side:
        return image

    scale = max_side / float(longest)
    return cv2.resize(
        image,
        (int(w * scale), int(h * scale)),
        interpolation=cv2.INTER_AREA,
    )


def make_portrait(image):
    """
    A4-only mode: one answer sheet. If scanner returns landscape, rotate to portrait.
    Upside-down scans are uncommon in flatbed workflows; keeping this one-step rule
    avoids slow 4-rotation brute force.
    """
    h, w = image.shape[:2]

    if w > h:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)

    return image


def crop_by_ink_fast(image):
    """
    Fast crop to the answer-sheet content. The V9 template has no outer full-page
    border, so we crop by visible ink and then add a small padding back so fixed
    virtual coordinates remain stable.
    """
    h, w = image.shape[:2]

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Keep printed template, handwriting, and filled bubbles. Ignore near-white scanner background.
    ink = (gray < 246).astype(np.uint8) * 255

    # Remove tiny dust while preserving thin printed borders.
    open_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
    ink = cv2.morphologyEx(ink, cv2.MORPH_OPEN, open_kernel, iterations=1)

    contours, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if not contours:
        return image

    image_area = h * w
    kept = []

    for contour in contours:
        area = cv2.contourArea(contour)
        x, y, bw, bh = cv2.boundingRect(contour)

        # Keep template panels and filled marks; discard dust.
        if area >= image_area * 0.00001 or (bw > w * 0.12 and bh > h * 0.01):
            kept.append(contour)

    if not kept:
        return image

    merged = np.vstack(kept)
    x, y, bw, bh = cv2.boundingRect(merged)

    # The printed V9 content starts around x=22,y=18 and ends around x=1031,y=1478
    # on a 1053x1494 virtual canvas. This padding reconstructs the missing margins.
    pad_x = int(max(bw * 0.028, 8))
    pad_y_top = int(max(bh * 0.018, 8))
    pad_y_bottom = int(max(bh * 0.018, 8))

    x1 = max(x - pad_x, 0)
    y1 = max(y - pad_y_top, 0)
    x2 = min(x + bw + pad_x, w)
    y2 = min(y + bh + pad_y_bottom, h)

    crop = image[y1:y2, x1:x2]

    if crop.size == 0:
        return image

    return crop


def pad_to_target_ratio(image, target_ratio=TARGET_RATIO):
    """
    Pad with white borders to 1000:1387 ratio without stretching geometry.
    """
    h, w = image.shape[:2]
    current_ratio = w / float(h)

    if abs(current_ratio - target_ratio) < 0.006:
        return image

    if current_ratio > target_ratio:
        # Too wide -> add vertical white padding.
        new_h = int(round(w / target_ratio))
        pad_total = max(new_h - h, 0)
        pad_top = pad_total // 2
        pad_bottom = pad_total - pad_top
        return cv2.copyMakeBorder(
            image,
            pad_top,
            pad_bottom,
            0,
            0,
            cv2.BORDER_CONSTANT,
            value=(255, 255, 255),
        )

    # Too narrow -> add horizontal white padding.
    new_w = int(round(h * target_ratio))
    pad_total = max(new_w - w, 0)
    pad_left = pad_total // 2
    pad_right = pad_total - pad_left
    return cv2.copyMakeBorder(
        image,
        0,
        0,
        pad_left,
        pad_right,
        cv2.BORDER_CONSTANT,
        value=(255, 255, 255),
    )


def normalize_a4_single_sheet(image):
    """
    Fast A4-only normalization pipeline:
    1) resize large scan;
    2) portrait orientation;
    3) ink crop;
    4) pad to A4 answer-sheet ratio;
    5) resize to fixed scanner canvas.
    """
    image = resize_for_speed(image)
    image = make_portrait(image)
    image = crop_by_ink_fast(image)
    image = pad_to_target_ratio(image)

    return cv2.resize(image, (SHEET_W, SHEET_H), interpolation=cv2.INTER_AREA)


# ============================================================
# MARK MASKS / FAST RATIO DETECTION
# ============================================================


def build_red_template_mask(image):
    """
    Rangli javoblar varaqasidagi qizil/pushti template chiziqlarini ajratadi.
    Bu layout topishda qo'l yozuvi va qora/ko'k bo'yoqlardan adashmaslik uchun kerak.
    Oq-qora scanlarda mask deyarli bo'sh bo'ladi va eski grayscale fallback ishlaydi.
    """
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    red_mask = cv2.inRange(
        hsv,
        np.array([155, 35, 70]),
        np.array([179, 255, 255]),
    )
    red_mask = cv2.bitwise_or(
        red_mask,
        cv2.inRange(
            hsv,
            np.array([0, 35, 70]),
            np.array([18, 255, 255]),
        ),
    )
    return red_mask

def build_marker_cache(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    blue_mask = cv2.inRange(
        hsv,
        np.array([82, 18, 8]),
        np.array([165, 255, 255]),
    )

    red_mask = build_red_template_mask(image)
    red_template_present = (
        float(np.count_nonzero(red_mask)) / float(red_mask.size or 1)
    ) >= 0.002

    saturation = hsv[:, :, 1]
    value = hsv[:, :, 2]

    dark_candidate = gray < 145

    # Rangli template bo'lsa, qizil/pushti chiziqlarni marker sifatida olmaymiz.
    # Oq-qora varaqda esa red_mask bo'sh bo'ladi, eski dark detection ishlayveradi.
    not_color_red_template = red_mask == 0

    dark_mask = np.zeros(gray.shape, dtype=np.uint8)
    dark_mask[np.logical_and(dark_candidate, not_color_red_template)] = 255

    # Mayda shovqinni kamaytirish, lekin haqiqiy bo'yalgan markazni saqlash.
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    blue_mask = cv2.morphologyEx(blue_mask, cv2.MORPH_OPEN, kernel, iterations=1)
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, kernel, iterations=1)

    marker_mask = cv2.bitwise_or(blue_mask, dark_mask)

    return {
        "image": image,
        "gray": gray,
        "hsv": hsv,
        "blue_mask": blue_mask,
        "dark_mask": dark_mask,
        "red_mask": red_mask,
        "red_template_present": red_template_present,
        "marker_mask": marker_mask,
    }

def _circle_masks(shape, radius):
    h, w = shape[:2]
    cx = w // 2
    cy = h // 2

    full_mask = np.zeros((h, w), dtype=np.uint8)
    center_mask = np.zeros((h, w), dtype=np.uint8)
    ring_mask = np.zeros((h, w), dtype=np.uint8)

    full_r = max(int(radius * 0.82), 2)
    center_r = max(int(radius * 0.50), 2)
    ring_inner_r = max(int(radius * 0.56), 2)
    ring_outer_r = max(int(radius * 0.86), 3)

    cv2.circle(full_mask, (cx, cy), full_r, 255, -1)
    cv2.circle(center_mask, (cx, cy), center_r, 255, -1)
    cv2.circle(ring_mask, (cx, cy), ring_outer_r, 255, -1)
    cv2.circle(ring_mask, (cx, cy), ring_inner_r, 0, -1)

    return full_mask, center_mask, ring_mask


def marker_ratio_cached(cache, center_x, center_y, radius):
    marker_mask = cache["marker_mask"]
    h, w = marker_mask.shape[:2]

    x1 = max(int(center_x - radius), 0)
    y1 = max(int(center_y - radius), 0)
    x2 = min(int(center_x + radius), w - 1)
    y2 = min(int(center_y + radius), h - 1)

    roi = marker_mask[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0

    full_mask, center_mask, ring_mask = _circle_masks(roi.shape, radius)

    def ratio(mask):
        total = int(np.count_nonzero(mask))
        if total <= 0:
            return 0.0
        selected = cv2.bitwise_and(roi, mask)
        return float(np.count_nonzero(selected)) / float(total)

    full_ratio = ratio(full_mask)
    center_ratio = ratio(center_mask)
    ring_ratio = ratio(ring_mask)

    corrected_center = max(0.0, center_ratio - ring_ratio * 0.35)
    corrected_full = max(0.0, full_ratio - ring_ratio * 0.20)

    return max(corrected_center, corrected_full)




def _masked_circle_ratio(binary_mask, center_x, center_y, radius, fill=0.72):
    h, w = binary_mask.shape[:2]

    x1 = max(int(center_x - radius), 0)
    y1 = max(int(center_y - radius), 0)
    x2 = min(int(center_x + radius), w - 1)
    y2 = min(int(center_y + radius), h - 1)

    roi = binary_mask[y1:y2, x1:x2]

    if roi.size == 0:
        return 0.0

    mask = np.zeros(roi.shape[:2], dtype=np.uint8)
    cv2.circle(
        mask,
        (roi.shape[1] // 2, roi.shape[0] // 2),
        max(int(radius * fill), 2),
        255,
        -1,
    )

    total = int(np.count_nonzero(mask))
    if total <= 0:
        return 0.0

    selected = cv2.bitwise_and(roi, mask)
    return float(np.count_nonzero(selected)) / float(total)



def _max_masked_circle_ratio_near(cache, mask_name, center_x, center_y, radius, fill=0.86):
    mask = cache[mask_name]
    offsets = [
        (0.0, 0.0),
        (-0.35, 0.0), (0.35, 0.0),
        (0.0, -0.35), (0.0, 0.35),
        (-0.35, -0.35), (0.35, -0.35),
        (-0.35, 0.35), (0.35, 0.35),
        # Qo'lda bo'yash markazdan sal chetga chiqsa ham ushlash uchun.
        # Radiusga nisbatan 0.65 xavfsiz: yonidagi bubblega yetib bormaydi.
        (-0.65, 0.0), (0.65, 0.0),
        (0.0, -0.65), (0.0, 0.65),
        (-0.50, -0.50), (0.50, -0.50),
        (-0.50, 0.50), (0.50, 0.50),
    ]
    best = 0.0
    for dx, dy in offsets:
        score = _masked_circle_ratio(
            mask,
            center_x=center_x + radius * dx,
            center_y=center_y + radius * dy,
            radius=radius,
            fill=fill,
        )
        if score > best:
            best = score
    return best


def _max_marker_ratio_near(cache, center_x, center_y, radius):
    offsets = [
        (0.0, 0.0),
        (-0.35, 0.0), (0.35, 0.0),
        (0.0, -0.35), (0.0, 0.35),
        (-0.35, -0.35), (0.35, -0.35),
        (-0.35, 0.35), (0.35, 0.35),
        # Qo'lda bo'yash markazdan sal chetga chiqsa ham ushlash uchun.
        # Radiusga nisbatan 0.65 xavfsiz: yonidagi bubblega yetib bormaydi.
        (-0.65, 0.0), (0.65, 0.0),
        (0.0, -0.65), (0.0, 0.65),
        (-0.50, -0.50), (0.50, -0.50),
        (-0.50, 0.50), (0.50, 0.50),
    ]
    best = 0.0
    for dx, dy in offsets:
        score = marker_ratio_cached(
            cache=cache,
            center_x=center_x + radius * dx,
            center_y=center_y + radius * dy,
            radius=radius,
        )
        if score > best:
            best = score
    return best

def answer_marker_ratio_cached(cache, center_x, center_y, radius):
    """
    A/B/C/D javob bubble uchun marker ratio.

    Rangli varaqada qizil template alohida ajratiladi va marker markazi ozroq
    siljigan bo'lsa ham yaqin atrofdan qidiriladi. Oq-qora varaqda eski
    konservativ cutoff saqlanadi.
    """

    if cache.get("red_template_present"):
        blue_ratio = _max_masked_circle_ratio_near(
            cache,
            "blue_mask",
            center_x=center_x,
            center_y=center_y,
            radius=radius,
            fill=0.86,
        )
        dark_score = _max_marker_ratio_near(
            cache=cache,
            center_x=center_x,
            center_y=center_y,
            radius=radius,
        )
        score = max(blue_ratio * 1.05, dark_score)
        # Rangli template bo‘lsa, qizil chiziq/harflar marker maskdan chiqarilgan.
        # Shu sabab ko‘k/qora haqiqiy belgi uchun pastroq threshold xavfsizroq.
        if score >= 0.16:
            return min(1.0, score)
        return 0.0

    blue_ratio = _masked_circle_ratio(
        cache["blue_mask"],
        center_x=center_x,
        center_y=center_y,
        radius=radius,
        fill=0.78,
    )

    if blue_ratio >= 0.12:
        return blue_ratio

    dark_score = marker_ratio_cached(
        cache=cache,
        center_x=center_x,
        center_y=center_y,
        radius=radius,
    )

    if dark_score >= 0.66:
        return dark_score * 0.82

    return 0.0


def answer_is_crossed_out(cache, center_x, center_y, radius, marker_ratio):
    """Ko‘k ruchkada X bilan bekor qilingan javob bubbllarini topadi."""
    if marker_ratio < 0.55:
        return False

    blue_mask = cache.get("blue_mask")
    if blue_mask is None or blue_mask.size == 0:
        return False

    height, width = blue_mask.shape[:2]
    x0 = max(0, int(center_x - radius * 1.7))
    x1 = min(width, int(center_x + radius * 1.7 + 1))
    y0 = max(0, int(center_y - radius * 1.7))
    y1 = min(height, int(center_y + radius * 1.7 + 1))
    crop = blue_mask[y0:y1, x0:x1]
    if crop.size == 0:
        return False

    # Telefon rasmida qizil doira cheti pushti/binafsha bo'lib, ko'k maskaga
    # tushib qoladi va oddiy bo'yalgan javob "X bilan o'chirilgan" deb
    # hisoblanardi. Qizil shablon pikselllarini chiqarib tashlaymiz.
    red_mask = cache.get("red_mask")
    if cache.get("red_template_present") and red_mask is not None:
        crop = cv2.bitwise_and(crop, cv2.bitwise_not(red_mask[y0:y1, x0:x1]))

    # X chiziqlari bubble chetidan tashqariga to‘rtta diagonal yo‘nalishda
    # chiqadi. Oddiy bo‘yash va qo‘shni qator shovqini odatda 1–2 yo‘nalishda
    # ko‘rinadi; kamida 3 ta kuchli diagonal talab qilamiz.
    yy, xx = np.ogrid[y0:y1, x0:x1]
    dx = xx - float(center_x)
    dy = yy - float(center_y)
    ink = crop > 0
    def sector_ink(angle):
        radians = np.deg2rad(angle)
        along = dx * np.cos(radians) + dy * np.sin(radians)
        across = -dx * np.sin(radians) + dy * np.cos(radians)
        sector = (
            (along >= radius * 0.90)
            & (along <= radius * 1.55)
            & (np.abs(across) <= radius * 0.14)
        )
        if not np.any(sector):
            return 0.0
        return float(np.mean(ink[sector]))

    # Doiradan chiqib ketgan (ortiqcha bo'yalgan yoki telefon rasmida yoyilgan)
    # oddiy belgi barcha yo'nalishda bir xil "toshadi". X esa faqat diagonal
    # bo'ylab chiqadi — shuning uchun gorizontal/vertikal yo'nalishdan ancha
    # ko'p bo'lishini talab qilamiz.
    axis_ink = float(np.mean([sector_ink(angle) for angle in (0, 90, 180, 270)]))
    strong_diagonals = 0

    for angle in (45, 135, 225, 315):
        diagonal_ink = sector_ink(angle)
        if diagonal_ink >= 0.20 and diagonal_ink >= axis_ink + 0.15:
            strong_diagonals += 1

    return strong_diagonals >= 3

# Compatibility wrapper for older imports/tests.
def marker_ratio_at(image, center_x, center_y, radius):
    return marker_ratio_cached(build_marker_cache(image), center_x, center_y, radius)


# ============================================================
# FIXED V9 A4-LAYOUT COORDINATES
# ============================================================

def virtual_to_warp_xy(x_virtual, y_virtual):
    return (x_virtual / V_W) * SHEET_W, (y_virtual / V_H) * SHEET_H


def make_answer_sheet_columns(question_count, column_size=30, max_columns=3):
    safe_count = max(0, min(_safe_int(question_count, 0), column_size * max_columns))
    numbers = list(range(1, safe_count + 1))
    return [numbers[start:start + column_size] for start in range(0, len(numbers), column_size)]


def answer_bubble_centers(question_count):
    centers = {}
    question_count = max(1, min(_safe_int(question_count, 90), 90))

    panel_top = 348
    panel_bottom = 1478
    panel_left = 22
    panel_gap = 15
    panel_w = (1053 - panel_left * 2 - panel_gap * 2) / 3
    header_h = 50

    bubble_rel_xs = [112, 172, 232, 292]
    row_start_y = panel_top + header_h + 21
    row_gap = (panel_bottom - 25 - row_start_y) / 29.0

    for col_index in range(3):
        x1 = panel_left + col_index * (panel_w + panel_gap)
        start_question = col_index * 30 + 1

        for row_index in range(30):
            question_number = start_question + row_index

            if question_number > question_count:
                continue

            y_virtual = row_start_y + row_index * row_gap
            centers[question_number] = {}

            for answer_index, label in enumerate(ANSWER_LABELS):
                x_virtual = x1 + bubble_rel_xs[answer_index]
                centers[question_number][label] = virtual_to_warp_xy(x_virtual, y_virtual)

    return centers


def horizontal_numeric_grid_centers(kind):
    num_x1 = 470
    num_x2 = 1031

    if kind == "id":
        row_ys = [75, 107, 139, 171]
    else:
        row_ys = [245, 276, 307]

    digits_left = num_x1 + 125
    digits_right = num_x2 - 28
    digit_xs = [
        digits_left + i * ((digits_right - digits_left) / 9.0)
        for i in range(10)
    ]

    centers = {}

    for place_index, y_virtual in enumerate(row_ys):
        centers[place_index] = {}

        for digit, x_virtual in enumerate(digit_xs):
            centers[place_index][digit] = virtual_to_warp_xy(x_virtual, y_virtual)

    return centers


# ============================================================
# ANSWER / NUMBER DETECTION
# ============================================================

def detect_answer_from_ratios(ratios, fill_threshold):
    """Bir javob, bo‘sh javob yoki bir nechta belgilangan javobni ajratadi."""
    if not ratios:
        return "BLANK"

    sorted_items = sorted(ratios.items(), key=lambda item: item[1], reverse=True)
    best_label, best_ratio = sorted_items[0]
    _, second_ratio = sorted_items[1]

    # Rangli varaqadagi bosma chiziq va qo‘shni qator shovqini odatda 0.2–0.3
    # atrofida bo‘ladi. Eski qat’iy chegara bo‘sh javobni noto‘g‘ri belgilashdan
    # saqlaydi.
    blank_cutoff = max(float(fill_threshold or 0.28), 0.36)

    if best_ratio < blank_cutoff:
        return "BLANK"

    weak_second_cutoff = max(float(fill_threshold or 0.28) * 0.80, 0.22)
    if second_ratio < weak_second_cutoff:
        return best_label

    if (best_ratio - second_ratio) >= 0.14:
        return best_label

    if second_ratio > 0 and best_ratio >= second_ratio * 1.55:
        return best_label

    if best_ratio < 0.50 and (best_ratio - second_ratio) < 0.12:
        return "BLANK"

    return "MULTIPLE"


def detect_answers(cache, question_count, fill_threshold):
    centers = answer_bubble_centers(question_count)
    detected_answers = {}
    raw_ratios = {}

    for question_number in range(1, int(question_count) + 1):
        if question_number not in centers:
            detected_answers[str(question_number)] = "BLANK"
            raw_ratios[str(question_number)] = {}
            continue

        ratios = {}

        for label in ANSWER_LABELS:
            x, y = centers[question_number][label]
            ratios[label] = answer_marker_ratio_cached(
                cache=cache,
                center_x=x,
                center_y=y,
                radius=15,
            )
            if answer_is_crossed_out(
                cache=cache,
                center_x=x,
                center_y=y,
                radius=15,
                marker_ratio=ratios[label],
            ):
                ratios[label] = 0.0

        answer_fill_threshold = 0.18 if cache.get("red_template_present") else fill_threshold

        detected_answers[str(question_number)] = detect_answer_from_ratios(
            ratios=ratios,
            fill_threshold=answer_fill_threshold,
        )
        raw_ratios[str(question_number)] = ratios

    return detected_answers, raw_ratios


def detect_digit_by_centers(cache, centers_for_place):
    ratios = {}

    for digit, (x, y) in centers_for_place.items():
        ratios[digit] = marker_ratio_cached(
            cache=cache,
            center_x=x,
            center_y=y,
            radius=13,
        )

    sorted_items = sorted(ratios.items(), key=lambda item: item[1], reverse=True)
    best_digit, best_ratio = sorted_items[0]
    _, second_ratio = sorted_items[1]

    if best_ratio >= 0.065 and best_ratio >= second_ratio * 1.18:
        return best_digit, ratios

    if best_ratio >= 0.105 and (best_ratio - second_ratio) >= 0.022:
        return best_digit, ratios

    return None, ratios


def detect_number_from_digit_centers(cache, centers, digit_count, field_name):
    digits = []
    raw_ratios = {}

    for place_index in range(digit_count):
        digit, ratios = detect_digit_by_centers(
            cache=cache,
            centers_for_place=centers[place_index],
        )
        raw_ratios[str(place_index)] = ratios
        digits.append(digit)

    if any(digit is None for digit in digits):
        return None, {
            "method": f"a4_fast_{field_name}_detection_failed",
            "digits": digits,
            "raw_ratios": raw_ratios,
        }

    number_text = "".join(str(digit) for digit in digits)
    number_value = int(number_text)

    return number_value, {
        "method": f"a4_fast_{field_name}_detection",
        "digits": digits,
        "number_text": number_text,
        field_name: number_value,
        "raw_ratios": raw_ratios,
    }


def detect_variant_number(cache, gray=None, fill_threshold=0.28):
    return detect_number_from_digit_centers(
        cache=cache,
        centers=horizontal_numeric_grid_centers("variant"),
        digit_count=3,
        field_name="variant_number",
    )


def detect_id_number(cache, gray=None, fill_threshold=0.28):
    return detect_number_from_digit_centers(
        cache=cache,
        centers=horizontal_numeric_grid_centers("id"),
        digit_count=4,
        field_name="id_number",
    )



# ============================================================
# DYNAMIC V9/A4 BOX DETECTION — ACCURACY FALLBACK
# ============================================================

def _bbox_iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x1 = max(ax, bx)
    y1 = max(ay, by)
    x2 = min(ax + aw, bx + bw)
    y2 = min(ay + ah, by + bh)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    union = aw * ah + bw * bh - inter
    return inter / float(union or 1)


def _layout_candidate_from_bbox(x, y, bw, bh, area):
    aspect = bw / float(bh or 1)
    return {
        "x": int(x),
        "y": int(y),
        "w": int(bw),
        "h": int(bh),
        "area": float(area),
        "aspect": aspect,
        "bbox": (int(x), int(y), int(bw), int(bh)),
        "center_x": int(x) + int(bw) / 2.0,
        "center_y": int(y) + int(bh) / 2.0,
    }


def _dedupe_layout_boxes(items, limit=3):
    output = []
    for item in items:
        duplicate = False
        for existing in output:
            if _bbox_iou(item["bbox"], existing["bbox"]) > 0.15:
                duplicate = True
                break
            if abs(item["center_x"] - existing["center_x"]) < min(item["w"], existing["w"]) * 0.55:
                duplicate = True
                break
        if not duplicate:
            output.append(item)
        if len(output) >= limit:
            break
    return output


def detect_v9_layout_boxes_from_red_mask(image):
    """
    Rangli javoblar varaqasida layoutni qizil template chiziqlari orqali topadi.
    Bu qo'l yozuvi/ko'k-qora bo'yoq sabab ID/Variant box noto'g'ri kengayib
    ketishini tuzatadi.
    """
    red_mask = build_red_template_mask(image)

    if float(np.count_nonzero(red_mask)) / float(red_mask.size or 1) < 0.002:
        return None

    # Strong closing can bridge the narrow gutter between neighboring panels.
    # Prefer the least modified mask; retain stronger repair for broken borders.
    for size, iterations in ((1, 1), (3, 1), (5, 2)):
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (size, size))
        closed = cv2.morphologyEx(red_mask, cv2.MORPH_CLOSE, kernel, iterations=iterations)
        layout = _layout_from_red_contours(closed)
        if layout:
            return layout
    return None


def _layout_from_red_contours(closed):

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    h, w = closed.shape[:2]

    candidates = []
    for contour in contours:
        area = cv2.contourArea(contour)
        x, y, bw, bh = cv2.boundingRect(contour)
        if bw <= 0 or bh <= 0:
            continue
        if bw < w * 0.08 or bh < h * 0.025:
            continue
        candidates.append(_layout_candidate_from_bbox(x, y, bw, bh, area))

    if not candidates:
        return None

    answer_candidates = [
        item for item in candidates
        if item["h"] > h * 0.35
        and 0.16 <= item["aspect"] <= 0.55
        and item["y"] > h * 0.16
    ]
    answer_candidates.sort(key=lambda item: item["area"], reverse=True)
    answer_boxes = _dedupe_layout_boxes(answer_candidates, limit=3)
    answer_boxes.sort(key=lambda item: item["x"])

    # V9 always prints three panels, even when only the first has questions.
    # A surviving right panel must never be renumbered as questions 1..30.
    if len(answer_boxes) != 3:
        return None

    answer_top_y = min(item["y"] for item in answer_boxes)

    top_candidates = [
        item for item in candidates
        if item["y"] < answer_top_y
        and item["w"] > w * 0.25
        and item["h"] > h * 0.09
        and item["aspect"] > 1.05
    ]

    if not top_candidates:
        return None

    # Eng o'ngdagi katta horizontal card — ID/Variant card.
    id_variant_box = sorted(
        top_candidates,
        key=lambda item: (item["center_x"], item["area"]),
        reverse=True,
    )[0]

    return {
        "answer_boxes": answer_boxes,
        "id_variant_box": id_variant_box,
    }


def normalize_answer_panel_heights(layout):
    """Uzilgan hoshiyali javob ustunini yonidagi ustunlar balandligiga moslaydi."""
    if not layout:
        return layout

    boxes = layout.get("answer_boxes") or []
    if len(boxes) != 3:
        return layout

    heights = sorted(int(box.get("h") or 0) for box in boxes)
    reference_height = heights[1]
    if reference_height <= 0:
        return layout

    # Uch javob paneli bir xil maketda. Skan chizig'i qizil hoshiyani uzib,
    # bitta panelni qisqa aniqlasa, qator oralig'i noto'g'ri siqilib ketadi.
    # Faqat aniq chetga chiqqan balandlikni tuzatamiz; y koordinatasi saqlanadi.
    tolerance = max(18, int(reference_height * 0.06))
    for box in boxes:
        height = int(box.get("h") or 0)
        if height > 0 and abs(height - reference_height) > tolerance:
            box["h"] = reference_height
            x, y, width = int(box["x"]), int(box["y"]), int(box["w"])
            box["bbox"] = (x, y, width, reference_height)
            box["aspect"] = width / float(reference_height)
            box["center_y"] = y + reference_height / 2.0

    return layout


def detect_v9_layout_boxes(image):
    """
    V9/V10 answer-sheet layoutni real scan ichidan topadi.
    Rangli varaqada avval qizil template bo'yicha topadi, oq-qora scanlarda esa
    adaptive grayscale fallback ishlaydi.
    """
    image = resize_for_speed(make_portrait(image), max_side=1500)

    red_layout = detect_v9_layout_boxes_from_red_mask(image)
    if red_layout:
        return normalize_answer_panel_heights(red_layout), image

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)

    binary = cv2.adaptiveThreshold(
        blur,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        41,
        9,
    )

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    h, w = gray.shape[:2]
    image_area = h * w
    candidates = []

    for contour in contours:
        area = cv2.contourArea(contour)
        x, y, bw, bh = cv2.boundingRect(contour)
        if bw <= 0 or bh <= 0:
            continue

        if area < image_area * 0.00018 and not (bw > w * 0.12 and bh > h * 0.03):
            continue
        if bw < w * 0.08 or bh < h * 0.025:
            continue

        candidates.append(_layout_candidate_from_bbox(x, y, bw, bh, area))

    if not candidates:
        return None, image

    answer_candidates = [
        item for item in candidates
        if item["h"] > h * 0.35
        and 0.16 <= item["aspect"] <= 0.55
        and item["y"] > h * 0.16
    ]
    answer_candidates.sort(key=lambda item: item["area"], reverse=True)
    answer_boxes = _dedupe_layout_boxes(answer_candidates, limit=3)
    answer_boxes.sort(key=lambda item: item["x"])

    if len(answer_boxes) != 3:
        return None, image

    answer_top_y = min(item["y"] for item in answer_boxes)

    top_candidates = [
        item for item in candidates
        if item["y"] < answer_top_y
        and item["w"] > w * 0.25
        and item["h"] > h * 0.09
        and item["aspect"] > 1.05
    ]

    if not top_candidates:
        top_candidates = [
            item for item in candidates
            if item["y"] < h * 0.32
            and item["w"] > w * 0.22
            and item["h"] > h * 0.06
            and item["aspect"] > 1.0
        ]

    if not top_candidates:
        return None, image

    id_variant_box = sorted(
        top_candidates,
        key=lambda item: (item["center_x"], item["area"]),
        reverse=True,
    )[0]

    layout = {
        "answer_boxes": answer_boxes,
        "id_variant_box": id_variant_box,
    }
    return normalize_answer_panel_heights(layout), image

def _fit_answer_column_lines_from_red_circles(image, box, base_rels):
    """
    Answer panel ichidagi qizil bubble konturlaridan A/B/C/D ustunlarining
    y bo'yicha siljishini o'rganadi. Scan biroz qiyshaygan bo'lsa pastki
    savollar ham to'g'ri markazdan o'qiladi.
    """
    if image is None:
        return None

    x, y, bw, bh = box["x"], box["y"], box["w"], box["h"]
    crop = image[y:y + bh, x:x + bw]
    if crop.size == 0:
        return None

    red_mask = build_red_template_mask(crop)
    if float(np.count_nonzero(red_mask)) / float(red_mask.size or 1) < 0.002:
        return None

    blur = cv2.medianBlur(red_mask, 5)
    min_radius = max(7, int(bw * 0.025))
    max_radius = max(12, int(bw * 0.060))

    circles = cv2.HoughCircles(
        blur,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=max(18, int(bh / 45)),
        param1=80,
        param2=12,
        minRadius=min_radius,
        maxRadius=max_radius,
    )

    if circles is None:
        return None

    points_by_label = {label: [] for label in ANSWER_LABELS}
    expected_xs = [bw * rel for rel in base_rels]
    max_dist = max(28, bw * 0.10)

    for circle in np.round(circles[0]).astype(int):
        cx, cy, radius = circle

        # Header va panel chiziqlarini chiqarib tashlash.
        if cy < bh * 0.045 or cy > bh * 0.985:
            continue
        if cx < bw * 0.20 or cx > bw * 0.98:
            continue

        distances = [abs(cx - expected_x) for expected_x in expected_xs]
        best_index = int(np.argmin(distances))
        if distances[best_index] <= max_dist:
            points_by_label[ANSWER_LABELS[best_index]].append((float(cy), float(cx)))

    fit_lines = {}
    for index, label in enumerate(ANSWER_LABELS):
        points = points_by_label[label]
        if len(points) >= 6:
            ys = np.array([point[0] for point in points], dtype=np.float64)
            xs = np.array([point[1] for point in points], dtype=np.float64)
            try:
                slope, intercept = np.polyfit(ys, xs, 1)
                fit_lines[label] = (float(slope), float(intercept))
            except Exception:
                fit_lines[label] = (0.0, float(expected_xs[index]))
        else:
            fit_lines[label] = (0.0, float(expected_xs[index]))

    return fit_lines


def dynamic_answer_centers_from_boxes(answer_boxes, question_count, image=None):
    centers = {}
    question_count = max(1, min(_safe_int(question_count, 90), 90))

    # Empirik rels: real scanned red template bbox ichida A/B/C/D markazlariga yaqin.
    # Hough calibration bo'lsa, shu qiymatlar faqat boshlang'ich taxmin sifatida ishlaydi.
    base_rels = [0.31, 0.49, 0.665, 0.84]

    row_start_rel = 71.0 / 1130.0
    row_last_rel = (1130.0 - 25.0) / 1130.0
    row_gap_rel = (row_last_rel - row_start_rel) / 29.0

    for col_index, item in enumerate(answer_boxes[:3]):
        x, y, bw, bh = item["x"], item["y"], item["w"], item["h"]
        start_question = col_index * 30 + 1
        fit_lines = _fit_answer_column_lines_from_red_circles(image, item, base_rels)

        for row_index in range(30):
            question_number = start_question + row_index
            if question_number > question_count:
                continue

            local_cy = bh * (row_start_rel + row_index * row_gap_rel)
            cy = y + local_cy
            centers[question_number] = {}

            for answer_index, label in enumerate(ANSWER_LABELS):
                if fit_lines and label in fit_lines:
                    slope, intercept = fit_lines[label]
                    local_cx = slope * local_cy + intercept
                else:
                    local_cx = bw * base_rels[answer_index]

                cx = x + local_cx
                centers[question_number][label] = (cx, cy)

    return centers

def dynamic_numeric_centers_from_box(id_variant_box, kind):
    x, y, bw, bh = id_variant_box["x"], id_variant_box["y"], id_variant_box["w"], id_variant_box["h"]

    # V9 numeric box virtual: x=470..1031, y=18..326.
    digits_left_rel = 125.0 / 561.0
    digits_right_rel = 533.0 / 561.0
    digit_xs = [
        x + bw * (digits_left_rel + i * ((digits_right_rel - digits_left_rel) / 9.0))
        for i in range(10)
    ]

    if kind == "id":
        rel_ys = [
            (75.0 - 18.0) / 308.0,
            (107.0 - 18.0) / 308.0,
            (139.0 - 18.0) / 308.0,
            (171.0 - 18.0) / 308.0,
        ]
    else:
        rel_ys = [
            (245.0 - 18.0) / 308.0,
            (276.0 - 18.0) / 308.0,
            (307.0 - 18.0) / 308.0,
        ]

    centers = {}
    for place_index, rel_y in enumerate(rel_ys):
        centers[place_index] = {}
        cy = y + bh * rel_y
        for digit, cx in enumerate(digit_xs):
            centers[place_index][digit] = (cx, cy)

    return centers


def detect_digit_by_dynamic_centers(cache, centers_for_place, radius):
    ratios = {}
    for digit, (x, y) in centers_for_place.items():
        ratios[digit] = marker_ratio_cached(
            cache=cache,
            center_x=x,
            center_y=y,
            radius=radius,
        )

    sorted_items = sorted(ratios.items(), key=lambda item: item[1], reverse=True)
    best_digit, best_ratio = sorted_items[0]
    _, second_ratio = sorted_items[1]

    # Oq-qora auto-fill, ko'k/qora ruchka va qalam uchun tolerant.
    if best_ratio >= 0.065 and best_ratio >= second_ratio * 1.18:
        return best_digit, ratios
    if best_ratio >= 0.105 and (best_ratio - second_ratio) >= 0.022:
        return best_digit, ratios

    return None, ratios


def detect_number_dynamic(cache, centers, digit_count, field_name, radius):
    digits = []
    raw_ratios = {}

    for place_index in range(digit_count):
        digit, ratios = detect_digit_by_dynamic_centers(
            cache=cache,
            centers_for_place=centers[place_index],
            radius=radius,
        )
        raw_ratios[str(place_index)] = ratios
        digits.append(digit)

    if any(digit is None for digit in digits):
        return None, {
            "method": f"dynamic_a4_{field_name}_detection_failed",
            "digits": digits,
            "raw_ratios": raw_ratios,
        }

    number_text = "".join(str(digit) for digit in digits)
    number_value = int(number_text)
    return number_value, {
        "method": f"dynamic_a4_{field_name}_detection",
        "digits": digits,
        "number_text": number_text,
        field_name: number_value,
        "raw_ratios": raw_ratios,
    }


def process_dynamic_a4_sheet(image, question_count, fill_threshold=0.28):
    layout, working = detect_v9_layout_boxes(image)
    if not layout:
        return None

    answer_boxes = layout["answer_boxes"]
    id_variant_box = layout["id_variant_box"]
    if not answer_boxes or not id_variant_box:
        return None

    cache = build_marker_cache(working)
    answer_centers = dynamic_answer_centers_from_boxes(answer_boxes, question_count, working)

    detected_answers = {}
    answer_raw = {}
    question_count = max(1, min(_safe_int(question_count, 90), 90))

    for question_number in range(1, question_count + 1):
        if question_number not in answer_centers:
            detected_answers[str(question_number)] = "BLANK"
            answer_raw[str(question_number)] = {}
            continue

        col_index = min((question_number - 1) // 30, len(answer_boxes) - 1)
        answer_radius = max(12, min(30, answer_boxes[col_index]["w"] * 0.052))

        ratios = {}
        for label in ANSWER_LABELS:
            x, y = answer_centers[question_number][label]
            ratios[label] = answer_marker_ratio_cached(
                cache=cache,
                center_x=x,
                center_y=y,
                radius=answer_radius,
            )
            if answer_is_crossed_out(
                cache=cache,
                center_x=x,
                center_y=y,
                radius=answer_radius,
                marker_ratio=ratios[label],
            ):
                ratios[label] = 0.0

        answer_fill_threshold = 0.18 if cache.get("red_template_present") else fill_threshold

        detected_answers[str(question_number)] = detect_answer_from_ratios(
            ratios=ratios,
            fill_threshold=answer_fill_threshold,
        )
        answer_raw[str(question_number)] = ratios

    digit_radius = max(8, min(24, id_variant_box["w"] * 0.024))

    variant_number, variant_raw = detect_number_dynamic(
        cache=cache,
        centers=dynamic_numeric_centers_from_box(id_variant_box, "variant"),
        digit_count=3,
        field_name="variant_number",
        radius=digit_radius,
    )
    id_number, id_raw = detect_number_dynamic(
        cache=cache,
        centers=dynamic_numeric_centers_from_box(id_variant_box, "id"),
        digit_count=4,
        field_name="id_number",
        radius=digit_radius,
    )

    return {
        "sheet_index": 1,
        "variant_number": variant_number,
        "id_number": id_number,
        "detected_answers": detected_answers,
        "variant_raw": variant_raw,
        "id_raw": id_raw,
        "answer_raw": answer_raw,
        "scanner_version": SCANNER_VERSION + "_dynamic_boxes",
        "layout_method": "dynamic_a4_v9_boxes",
    }


def _result_quality(result):
    if not result:
        return -1
    answers = result.get("detected_answers") or {}
    non_blank = sum(1 for v in answers.values() if v not in ["BLANK", "MULTIPLE", None, ""])
    quality = non_blank
    if result.get("variant_number") is not None:
        quality += 60
    if result.get("id_number") is not None:
        quality += 35
    return quality

# ============================================================
# MAIN PROCESSOR
# ============================================================

def _is_confident_result(result, question_count):
    if not result:
        return False
    # Telefon rasmida layout (3 ta javob paneli) topilmasa, natijaga ishonmaymiz.
    if result.get("layout_method") not in ("dynamic_a4_v9_boxes", "photo_first_column_grid"):
        return False
    answers = result.get("detected_answers") or {}
    non_blank = sum(1 for v in answers.values() if v not in ["BLANK", "MULTIPLE", None, ""])
    has_number = result.get("variant_number") is not None or result.get("id_number") is not None
    return has_number and non_blank >= max(1, min(3, question_count // 10))


def _process_answer_sheet_image_bytes(image_bytes, question_count, fill_threshold=0.28):
    """
    Scanner rasmi ham, telefon kamerasi bilan olingan rasm ham qabul qilinadi.

    - Scanner rasmi (oq chetli, tekis) — eski tez yo'l o'zgarishsiz.
    - Telefon rasmi — avval perspektiva va soya to'g'rilanadi
      (photo_normalizer), keyin xuddi scan kabi o'qiladi.
    """
    np_array = np.frombuffer(image_bytes, np.uint8)
    # IMREAD_COLOR telefon rasmlaridagi EXIF burilishini ham hisobga oladi.
    image = cv2.imdecode(np_array, cv2.IMREAD_COLOR)

    if image is None:
        raise ValueError("Rasmni o‘qib bo‘lmadi. JPG yoki PNG formatda yuklang.")

    question_count = max(1, min(_safe_int(question_count, 90), 90))

    from exams.services.photo_normalizer import iter_phone_photo_candidates, looks_like_flatbed_scan

    scan_result = None
    if looks_like_flatbed_scan(image):
        scan_result = _process_decoded_sheet(image, question_count, fill_threshold)
        scan_result["source_kind"] = "scan"
        if _is_confident_result(scan_result, question_count):
            return scan_result

    # Telefon suratida umumiy ramka siljisa ham raqam kataklarini mustaqil tekshiramiz.
    photo_numbers = None
    if not scan_result:
        from exams.services.photo_numbers import read_photo_numbers
        photo_numbers = read_photo_numbers(image)

    def attach_photo_numbers(result):
        if result and photo_numbers:
            for key, value in photo_numbers.items():
                if result.get(key) is None:
                    result[key] = value
        return result

    best = attach_photo_numbers(scan_result)
    for method, candidate in iter_phone_photo_candidates(image):
        result = _process_decoded_sheet(candidate, question_count, fill_threshold)
        result["source_kind"] = "photo"
        result["photo_method"] = method
        attach_photo_numbers(result)
        # Ramka topilmagan suratda tekislangan rasmning birinchi javob
        # ustuni va raqam blokini birgalikda tekshiramiz.
        if not _is_confident_result(result, question_count) and question_count <= 30:
            from exams.services.photo_numbers import read_photo_numbers
            from exams.services.photo_answers import read_first_column_answers
            numbers = read_photo_numbers(candidate)
            if numbers and numbers.get("variant_number", 0) > 0:
                answers = read_first_column_answers(candidate, question_count)
                if answers and sum(v in ANSWER_LABELS for v in answers.values()) >= max(3, question_count * 0.8):
                    result = dict(result, **numbers, detected_answers=answers,
                                  layout_method="photo_first_column_grid")
                    result.pop("quality_warning", None)
        if _is_confident_result(result, question_count):
            best = result
            break
        if best is None or _result_quality(result) > _result_quality(best):
            best = result

    if scan_result is None and not _is_confident_result(best, question_count):
        # Telefon rasmi juda tekis olingan bo'lishi mumkin — eski yo'lni ham sinaymiz.
        original = _process_decoded_sheet(image, question_count, fill_threshold)
        original["source_kind"] = "photo_raw"
        attach_photo_numbers(original)
        if best is None or _result_quality(original) > _result_quality(best):
            best = original

    if best.get("source_kind") != "scan" and not _is_confident_result(best, question_count):
        # Varaq shabloni topilmagan telefon rasmida raqamlar tasodifiy o'qilishi
        # mumkin — noto'g'ri variantga baho qo'yilmasin.
        best["variant_number"] = photo_numbers.get("variant_number") if photo_numbers else None
        best["id_number"] = photo_numbers.get("id_number") if photo_numbers else None
        best["quality_warning"] = (
            "Rasm sifati past yoki varaq to'liq ko'rinmayapti. "
            "Varaqni tekis joyga qo'yib, 4 burchagi ko'rinadigan qilib qayta suratga oling."
        )

    # Ramka uzilgan suratda javob kataklarini alohida tekshiramiz.
    if best.get("layout_method") != "dynamic_a4_v9_boxes" and photo_numbers and question_count <= 30:
        from exams.services.photo_answers import read_first_column_answers
        answers = read_first_column_answers(image, question_count)
        if answers and sum(v in ANSWER_LABELS for v in answers.values()) >= max(3, question_count * 0.8):
            best["detected_answers"] = answers
            best["variant_number"] = photo_numbers["variant_number"]
            best["id_number"] = photo_numbers["id_number"]
            best.pop("quality_warning", None)
            best["layout_method"] = "photo_first_column_grid"
    best["sheets"] = [dict(best, sheets=None)]
    return best


def _process_decoded_sheet(image, question_count, fill_threshold=0.28):

    # 1) Fast dynamic scanner.
    # Oldingi V3 har doim dynamic + fixed fallbackni ikkalasini ham ishlatar edi.
    # Shu 2 baravar processing vaqt olgan. Endi dynamic natija yetarli bo'lsa,
    # darhol qaytaramiz.
    dynamic_result = process_dynamic_a4_sheet(
        image=image,
        question_count=question_count,
        fill_threshold=fill_threshold,
    )

    if dynamic_result:
        answers = dynamic_result.get("detected_answers") or {}
        non_blank = sum(
            1 for value in answers.values()
            if value not in ["BLANK", "MULTIPLE", None, ""]
        )

        has_number = (
            dynamic_result.get("variant_number") is not None
            or dynamic_result.get("id_number") is not None
        )

        # A4 real scan uchun normal case:
        # - ID/variantdan kamida bittasi topiladi;
        # - javoblardan kamida bir nechtasi topiladi.
        # Shunda fixed fallbackga o'tmaymiz.
        if has_number and non_blank >= max(3, min(8, question_count // 4)):
            result = dict(dynamic_result)
            result["sheets"] = [dict(result)]
            result["sheet_count"] = 1
            result["fast_path"] = "dynamic_short_circuit"
            return result

        # Ba'zan variant bazada bo'lmasligi yoki ID bo'sh bo'lishi mumkin.
        # Javoblar kuchli topilsa ham dynamic natijani qabul qilamiz.
        if non_blank >= max(8, question_count // 2):
            result = dict(dynamic_result)
            result["sheets"] = [dict(result)]
            result["sheet_count"] = 1
            result["fast_path"] = "dynamic_answers_only"
            return result

    # 2) Fallback only when dynamic scanner weak/failed.
    normalized = normalize_a4_single_sheet(image)
    cache = build_marker_cache(normalized)

    variant_number, variant_raw = detect_variant_number(
        cache=cache,
        fill_threshold=fill_threshold,
    )

    id_number, id_raw = detect_id_number(
        cache=cache,
        fill_threshold=fill_threshold,
    )

    detected_answers, answer_raw = detect_answers(
        cache=cache,
        question_count=question_count,
        fill_threshold=fill_threshold,
    )

    fixed_result = {
        "sheet_index": 1,
        "variant_number": variant_number,
        "id_number": id_number,
        "detected_answers": detected_answers,
        "variant_raw": variant_raw,
        "id_raw": id_raw,
        "answer_raw": answer_raw,
        "scanner_version": SCANNER_VERSION + "_fixed_fallback",
        "layout_method": "fixed_v9_normalized",
        "fast_path": "fallback",
    }

    result = dynamic_result if _result_quality(dynamic_result) >= _result_quality(fixed_result) else fixed_result

    result = dict(result)
    result["sheets"] = [dict(result)]
    result["sheet_count"] = 1
    return result


def process_answer_sheet_image_bytes(image_bytes, question_count, fill_threshold=0.28):
    result = _process_answer_sheet_image_bytes(image_bytes, question_count, fill_threshold)
    return result
