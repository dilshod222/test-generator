"""
Telefon kamerasi bilan olingan javob varaqasi rasmlarini scanner rasmiga
o'xshash ko'rinishga keltiradi.

Muammo: telefon rasmi qiyshiq (perspektiva), stol foni ko'rinadi, soya va
notekis yorug'lik bo'ladi. Mavjud OMR algoritmi esa tekis scan kutadi.

Yechim:
1) Rasm kichraytiriladi (tezlik uchun) va yorug'lik tekislanadi
   (soya va sarg'ish tus olib tashlanadi, ranglar saqlanadi).
2) Varaqdagi qizil shablon chiziqlari bo'yicha 4 burchak topiladi.
   Qizil shablon bo'lmasa (oq-qora nusxa) — oq qog'oz chegarasi bo'yicha.
3) Perspektiva to'g'rilanadi va varaq A4 scan o'lchamiga (1654x2339, ~200 dpi)
   joylashtiriladi. Natija mavjud skaner algoritmiga beriladi.
"""

import cv2
import numpy as np


# A4 @ ~200 dpi — mavjud skaner shu o'lchamdagi scanlarda sinalgan.
OUT_W = 1654
OUT_H = 2339

# V9 shablonining qizil kontenti A4 sahifada egallagan joyi (nisbiy).
CONTENT_LEFT = 0.0200
CONTENT_RIGHT = 0.9788
CONTENT_TOP = 0.0115
CONTENT_BOTTOM = 0.9893

DETECT_MAX_SIDE = 1400
WORK_MAX_SIDE = 2600


def _resize_max(image, max_side):
    h, w = image.shape[:2]
    longest = max(h, w)
    if longest <= max_side:
        return image, 1.0
    scale = max_side / float(longest)
    resized = cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return resized, scale


def flatten_illumination(image):
    """
    Soya va notekis yorug'likni olib tashlaydi. Har bir rang kanali o'zining
    "fon yorug'ligi"ga bo'linadi — oq qog'oz oq bo'ladi, ko'k/qora bo'yoq va
    qizil shablon rangi saqlanadi.
    """
    h, w = image.shape[:2]
    small_scale = 0.25
    small = cv2.resize(image, (max(1, int(w * small_scale)), max(1, int(h * small_scale))), interpolation=cv2.INTER_AREA)

    # Dilate — qorong'i chiziq/bo'yoqlarni yo'qotib, faqat qog'oz yorug'ligini qoldiradi.
    kernel_size = max(7, int(min(small.shape[:2]) * 0.035) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    background = cv2.dilate(small, kernel)
    background = cv2.medianBlur(background, 5 if kernel_size < 25 else 7)
    background = cv2.GaussianBlur(background, (0, 0), kernel_size / 2.0)
    background = cv2.resize(background, (w, h), interpolation=cv2.INTER_LINEAR)

    background = np.maximum(background, 1)
    flattened = cv2.divide(image, background, scale=255)

    return flattened


def _red_mask(image):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([160, 50, 60]), np.array([179, 255, 255]))
    mask = cv2.bitwise_or(mask, cv2.inRange(hsv, np.array([0, 50, 60]), np.array([10, 255, 255])))
    return mask


def _quad_from_points(points, image_shape):
    """Konveks qobiqdan 4 burchakli ko'pburchak ajratadi."""
    hull = cv2.convexHull(points.reshape(-1, 1, 2).astype(np.int32))
    perimeter = cv2.arcLength(hull, True)

    for factor in (0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.07, 0.09):
        approx = cv2.approxPolyDP(hull, perimeter * factor, True)
        if len(approx) == 4:
            return approx.reshape(4, 2).astype(np.float32)

    # Burchaklar yumaloq bo'lsa ham ishlashi uchun: eng chetki 4 nuqta.
    pts = hull.reshape(-1, 2).astype(np.float32)
    s = pts.sum(axis=1)
    d = pts[:, 0] - pts[:, 1]
    return np.float32([
        pts[np.argmin(s)],
        pts[np.argmax(d)],
        pts[np.argmax(s)],
        pts[np.argmin(d)],
    ])


def _order_clockwise(quad):
    center = quad.mean(axis=0)
    angles = np.arctan2(quad[:, 1] - center[1], quad[:, 0] - center[0])
    ordered = quad[np.argsort(angles)]  # rasm koordinatasida soat yo'nalishi bo'yicha

    # Birinchi qirra (yuqori) qisqa tomon bo'lsin — varaq tik (portrait) bo'ladi.
    def edge(i):
        return np.linalg.norm(ordered[(i + 1) % 4] - ordered[i])

    if edge(0) + edge(2) > edge(1) + edge(3):
        ordered = np.roll(ordered, -1, axis=0)

    # Yuqori-chap burchakni iloji boricha yuqoriga olamiz (180° holati keyin tekshiriladi).
    if ordered[0][1] + ordered[1][1] > ordered[2][1] + ordered[3][1]:
        ordered = np.roll(ordered, 2, axis=0)

    return ordered


def _quad_is_reasonable(quad, image_shape):
    h, w = image_shape[:2]
    area = abs(cv2.contourArea(quad.reshape(-1, 1, 2)))
    if area < h * w * 0.12:
        return False

    sides = [np.linalg.norm(quad[(i + 1) % 4] - quad[i]) for i in range(4)]
    short_side = (sides[0] + sides[2]) / 2.0
    long_side = (sides[1] + sides[3]) / 2.0
    if short_side <= 0:
        return False
    ratio = long_side / short_side
    # A4 kontent nisbati ~1.43; perspektiva bilan keng diapazon.
    return 1.05 <= ratio <= 2.1


def find_template_quad(image):
    """Qizil shablon chiziqlarining tashqi 4 burchagini topadi."""
    mask = _red_mask(image)
    h, w = mask.shape[:2]

    if float(np.count_nonzero(mask)) / float(mask.size or 1) < 0.0015:
        return None

    # Kichik yoki xira rasmlarda ingichka chiziqlar uziladi — kuchliroq yopamiz.
    # Qo'shni panellar qo'shilib ketsa ham zarari yo'q: bizga faqat tashqi chegara kerak.
    close_size = max(5, int(round(max(h, w) / 220.0)) | 1)
    mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (close_size, close_size)),
        iterations=1,
    )
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)

    # Faqat panel ramkalari — katta, lekin ichi bo'sh (ingichka chiziqlar).
    # Jigarrang stol, qizil buyumlar kabi yaxlit dog'lar hisobga olinmaydi.
    big = []
    small = []
    for index in range(1, count):
        x, y, bw, bh, pixels = stats[index]
        if pixels < 6:
            continue
        density = pixels / float(bw * bh)
        if bw > w * 0.15 and bh > h * 0.08:
            if density <= 0.45:
                big.append(index)
        elif density <= 0.85 and max(bw, bh) < max(h, w) * 0.3:
            small.append(index)

    if len(big) < 2:
        return None

    # Past sifatli rasmda ramka chiziqlari uzilib, mayda bo'laklarga bo'linadi.
    # Katta ramkalar atrofidagi mayda qizil bo'laklarni ham qo'shamiz
    # (stol ustidagi uzoqdagi qizil narsalar esa tashqarida qoladi).
    bx1 = min(stats[i][0] for i in big)
    by1 = min(stats[i][1] for i in big)
    bx2 = max(stats[i][0] + stats[i][2] for i in big)
    by2 = max(stats[i][1] + stats[i][3] for i in big)
    margin_x = (bx2 - bx1) * 0.12
    margin_y = (by2 - by1) * 0.12
    selected = list(big)
    for index in small:
        x, y, bw, bh, _ = stats[index]
        if x >= bx1 - margin_x and y >= by1 - margin_y and x + bw <= bx2 + margin_x and y + bh <= by2 + margin_y:
            selected.append(index)

    keep = np.isin(labels, np.array(selected, dtype=labels.dtype))
    ys, xs = np.nonzero(keep)
    big = [np.stack([xs, ys], axis=1)]

    points = np.vstack(big)
    quad = _quad_from_points(points, mask.shape)
    if quad is None:
        return None
    quad = _order_clockwise(quad)
    if not _quad_is_reasonable(quad, mask.shape):
        return None
    return quad


def find_frame_quad(image):
    """
    Panellar ramkasini rangga qaramasdan (yorqinlik bo'yicha) topadi.

    Telefon rasmi past sifatli yoki siqilgan bo'lsa, ingichka qizil chiziqlar
    rangini yo'qotadi (xira pushti/kulrang bo'lib qoladi) — lekin baribir qog'ozdan
    qoraroq. Shuning uchun adaptive threshold bilan har bir panelning tashqi
    to'rtburchagi topiladi va ularning umumiy chegarasi olinadi.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    block = max(15, int(max(h, w) / 40) | 1)
    binary = cv2.adaptiveThreshold(
        cv2.GaussianBlur(gray, (3, 3), 0),
        255,
        cv2.ADAPTIVE_THRESH_MEAN_C,
        cv2.THRESH_BINARY_INV,
        block,
        6,
    )
    close_size = max(3, int(round(max(h, w) / 400.0)) | 1)
    binary = cv2.morphologyEx(
        binary,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_RECT, (close_size, close_size)),
    )

    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    image_area = float(h * w)
    panels = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < image_area * 0.02 or area > image_area * 0.6:
            continue
        x, y, bw, bh = cv2.boundingRect(contour)
        # Kadr chetiga tegib turgan shakl — bu qog'oz/stol chegarasi, panel emas.
        if x <= 2 or y <= 2 or x + bw >= w - 2 or y + bh >= h - 2:
            continue
        # Soya yoki buklanish chizig'i ramkaga tegsa, kontur 4 burchakli bo'lmay
        # qoladi. Shuning uchun qobiqdan 4 burchak olib, kontur uni deyarli
        # to'liq to'ldirishini tekshiramiz (to'rtburchakka o'xshashmi).
        quad = _quad_from_points(contour.reshape(-1, 2), gray.shape)
        quad_area = abs(cv2.contourArea(quad.reshape(-1, 1, 2)))
        if quad_area <= 0 or area / quad_area < 0.88:
            continue
        panels.append(quad)

    if len(panels) < 3:
        return None

    # Bir panelning ichki va tashqi chizig'i ikki marta topilishi mumkin — zarari yo'q.
    points = np.vstack(panels).astype(np.float32)
    quad = _quad_from_points(points, gray.shape)
    if quad is None:
        return None
    quad = _order_clockwise(quad)
    if not _quad_is_reasonable(quad, gray.shape):
        return None
    return quad



def find_paper_quad(image):
    """Oq qog'oz varaqning 4 burchagini topadi (qizil shablon bo'lmasa)."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, binary = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8), iterations=2)

    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    largest = max(contours, key=cv2.contourArea)
    if cv2.contourArea(largest) < h * w * 0.2:
        return None

    x, y, bw, bh = cv2.boundingRect(largest)
    # Qog'oz butun kadrni egallasa — bu foto emas, chegarani aniqlab bo'lmaydi.
    if bw > w * 0.985 and bh > h * 0.985:
        return None

    quad = _quad_from_points(largest.reshape(-1, 2), gray.shape)
    if quad is None:
        return None
    quad = _order_clockwise(quad)
    if not _quad_is_reasonable(quad, gray.shape):
        return None
    return quad


def _warp(image, quad, content_box):
    left, top, right, bottom = content_box
    dst = np.float32([
        [OUT_W * left, OUT_H * top],
        [OUT_W * right, OUT_H * top],
        [OUT_W * right, OUT_H * bottom],
        [OUT_W * left, OUT_H * bottom],
    ])
    matrix = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    return cv2.warpPerspective(
        image,
        matrix,
        (OUT_W, OUT_H),
        flags=cv2.INTER_AREA if max(image.shape[:2]) > OUT_H else cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def looks_like_flatbed_scan(image):
    """
    Scanner rasmi: chetlari deyarli oq va bir xil. Telefon rasmi: chetida stol
    foni yoki soya bor. Scanner rasmlari uchun eski yo'l o'zgarishsiz qoladi.
    """
    small, _ = _resize_max(image, 600)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    band = max(3, int(min(h, w) * 0.02))
    border = np.concatenate([
        gray[:band, :].ravel(),
        gray[-band:, :].ravel(),
        gray[:, :band].ravel(),
        gray[:, -band:].ravel(),
    ])
    paper = np.percentile(gray, 90)
    return float(np.median(border)) >= 225 and float(np.percentile(border, 10)) >= 200 and paper >= 225


def iter_phone_photo_candidates(image):
    """
    Telefon rasmidan scan ko'rinishidagi nomzod rasmlarni beradi (generator).

    Har bir element: (method, tekislangan_rasm). Avval qizil shablon bo'yicha
    (eng aniq), keyin oq qog'oz chegarasi bo'yicha. Har birining 180° burilgan
    varianti ham beriladi — varaq teskari suratga olingan bo'lishi mumkin.
    Chaqiruvchi ishonchli natija topgach to'xtatadi, ortiqcha ish qilinmaydi.
    """
    work, _ = _resize_max(image, WORK_MAX_SIDE)
    flat = flatten_illumination(work)
    detect, detect_scale = _resize_max(flat, DETECT_MAX_SIDE)
    # Qog'oz chegarasi yorug'lik tekislanmagan rasmda yaxshi ko'rinadi
    # (tekislash stol fonini ham oqartirib yuboradi).
    raw_detect, _ = _resize_max(work, DETECT_MAX_SIDE)

    attempts = (
        ("phone_template_quad", find_template_quad, detect, (CONTENT_LEFT, CONTENT_TOP, CONTENT_RIGHT, CONTENT_BOTTOM)),
        ("phone_frame_quad", find_frame_quad, detect, (CONTENT_LEFT, CONTENT_TOP, CONTENT_RIGHT, CONTENT_BOTTOM)),
        ("phone_paper_quad", find_paper_quad, raw_detect, (0.0, 0.0, 1.0, 1.0)),
    )

    for method, finder, source, content_box in attempts:
        quad = finder(source)
        if quad is None:
            continue
        warped = _warp(flat, quad / detect_scale, content_box)
        yield method, warped
        yield method + "_180", cv2.rotate(warped, cv2.ROTATE_180)
        if method == "phone_frame_quad":
            # Ayrim suratlarda faqat pastki javob panellari ramka sifatida
            # topiladi. Yuqoridagi ism va raqam qismini ham qamrab olamiz.
            unit = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
            transform = cv2.getPerspectiveTransform(unit, quad.astype(np.float32))
            extended = cv2.perspectiveTransform(
                np.float32([[[0, -0.30], [1, -0.30], [1, 1], [0, 1]]]), transform
            )[0]
            if np.all(np.isfinite(extended)) and np.min(extended[:, 1]) > -detect.shape[0] * 0.08:
                full = _warp(flat, extended / detect_scale, content_box)
                yield "phone_frame_with_header", full
                yield "phone_frame_with_header_180", cv2.rotate(full, cv2.ROTATE_180)
