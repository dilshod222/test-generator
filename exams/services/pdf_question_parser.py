"""PDF testlarini savol va javob rasmlariga ajratish."""
import re
from io import BytesIO

import fitz
from docx import Document
from docx.shared import Cm
from PIL import Image


QUESTION_MARKER = re.compile(r"^\s*(\d{1,3})\s*[.)]\s*")
OPTION_MARKER = re.compile(r"(?<!\w)([ABCDАБСД])\)[ \t\u00a0]*", re.IGNORECASE)
LABELS = {"A": 1, "B": 2, "C": 3, "D": 4, "А": 1, "Б": 2, "С": 3, "Д": 4}


def _line_char_x(line, offset):
    words = line["words"]
    cursor = 0
    for word in words:
        text = word["text"]
        end = cursor + len(text)
        if offset <= end:
            if not text:
                return word["x0"]
            fraction = max(0.0, min(1.0, (offset - cursor) / len(text)))
            return word["x0"] + (word["x1"] - word["x0"]) * fraction
        cursor = end + 1
    return line["x1"]


def _extract_page_items(page):
    grouped = {}
    for word in page.get_text("words"):
        x0, y0, x1, y1, text, block_number, line_number, _word_number = word
        key = (block_number, line_number)
        item = grouped.setdefault(key, {"words": [], "x0": x0, "y0": y0, "x1": x1, "y1": y1})
        item["words"].append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
        item["x0"] = min(item["x0"], x0)
        item["y0"] = min(item["y0"], y0)
        item["x1"] = max(item["x1"], x1)
        item["y1"] = max(item["y1"], y1)

    lines = []
    for item in grouped.values():
        item["words"].sort(key=lambda word: word["x0"])
        item["text"] = " ".join(word["text"] for word in item["words"])
        lines.append(item)

    image_items = []
    for block in page.get_text("dict").get("blocks", []):
        if block.get("type") != 1 or not block.get("image"):
            continue
        image_items.append({"type": "image", "bbox": fitz.Rect(block["bbox"])})

    for drawing in page.get_drawings():
        bbox = fitz.Rect(drawing.get("rect", (0, 0, 0, 0)))
        if bbox.width < 14 or bbox.height < 12 or bbox.width * bbox.height < 220:
            continue
        if bbox.width > page.rect.width * 0.82 or bbox.height > page.rect.height * 0.28:
            continue
        image_items.append({"type": "drawing", "bbox": bbox})

    return lines, image_items


def _page_crop(page, rect):
    rect = fitz.Rect(rect) & page.rect
    if rect.is_empty or rect.width < 2 or rect.height < 2:
        return None
    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), clip=rect, alpha=False)
    return pixmap.tobytes("png")


def _column_rect(page, column):
    middle = page.rect.width / 2
    return fitz.Rect(0, 0, middle, page.rect.height) if column == 0 else fitz.Rect(middle, 0, page.rect.width, page.rect.height)


def _segment_crop(page, line, start_offset, end_offset, column_rect):
    x0 = max(column_rect.x0, min(line["x1"], _line_char_x(line, start_offset) - 0.5))
    x1 = min(column_rect.x1, max(x0 + 2, _line_char_x(line, end_offset) + 0.5))
    y0 = max(0, line["y0"] - 1.2)
    y1 = min(page.rect.height, line["y1"] + 1.2)
    png = _page_crop(page, fitz.Rect(x0, y0, x1, y1))
    return (png, max(0.6, min(7.8, (x1 - x0) * 2.54 / 72))) if png else None


def _whole_line_crop(page, line, column_rect):
    rect = fitz.Rect(
        max(column_rect.x0, line["x0"] - 0.5),
        max(0, line["y0"] - 1.2),
        min(column_rect.x1, line["x1"] + 0.5),
        min(page.rect.height, line["y1"] + 1.2),
    )
    png = _page_crop(page, rect)
    return (png, max(0.6, min(7.8, rect.width * 2.54 / 72))) if png else None


def _compose_fragments(fragments):
    if not fragments:
        return None
    images = []
    for png, _width in fragments:
        try:
            image = Image.open(BytesIO(png)).convert("RGB")
            images.append(image)
        except Exception:
            continue
    if not images:
        return None
    width = max(image.width for image in images)
    gap = 2
    height = sum(image.height for image in images) + gap * (len(images) - 1)
    canvas = Image.new("RGB", (width, height), "white")
    y = 0
    for image in images:
        canvas.paste(image, (0, y))
        y += image.height + gap
    output = BytesIO()
    canvas.save(output, format="PNG", optimize=True)
    return output.getvalue(), max(width_cm for _png, width_cm in fragments)


def parse_questions_from_pdf(file_path):
    try:
        pdf = fitz.open(file_path)
    except Exception as error:
        raise ValueError("PDF faylni ochib bo‘lmadi. Fayl shikastlanmaganini tekshiring.") from error

    try:
        if pdf.is_encrypted:
            raise ValueError("Parol bilan himoyalangan PDFni o‘qib bo‘lmaydi. Parolsiz nusxasini yuklang.")

        pages = []
        question_columns = set()
        for page_number, page in enumerate(pdf, start=1):
            lines, image_items = _extract_page_items(page)
            if not lines:
                pages.append((page, [], image_items))
                continue
            for line in lines:
                if QUESTION_MARKER.match(line["text"]):
                    question_columns.add(1 if (line["x0"] + line["x1"]) / 2 >= page.rect.width / 2 else 0)
            pages.append((page, lines, image_items))

        if not any(lines for _page, lines, _images in pages):
            raise ValueError("PDF ichidan matn topilmadi. Skanerlangan PDFni avval matn taniladigan OCR ko‘rinishida saqlang.")

        two_columns = len(question_columns) > 1
        parsed = []
        current = None
        seen_numbers = set()
        scratch = Document()
        source_table = scratch.add_table(rows=0, cols=5)

        def ensure_complete(number):
            if current is None:
                return
            if current["option_count"] != 4 or any(not part for part in current["parts"]):
                raise ValueError(f"{number}-savolda A), B), C), D) javoblarining hammasi topilmadi.")
            finalized = source_table.add_row().cells
            for cell, fragments in zip(finalized, current["parts"]):
                composed = _compose_fragments(fragments)
                if not composed:
                    raise ValueError(f"{current['number']}-savol yoki javob variantlaridan biri PDFdan ajratilmadi.")
                png, width_cm = composed
                cell.paragraphs[0].add_run().add_picture(BytesIO(png), width=Cm(width_cm))
            parsed.append({
                "source_row": len(parsed) + 1,
                "source_id": f"pdf-{len(parsed) + 1}",
                "source_number": current["number"],
                "source_file": "",
                "question_cell": finalized[0],
                "options": [
                    {"original_label": label, "cell": finalized[index + 1]}
                    for index, label in enumerate("ABCD")
                ],
                # PDFdan to‘g‘ri javob aniqlanmaydi; keyin javob kiritish sahifasida to‘ldiriladi.
                "correct_original_label": "",
            })

        for page, lines, image_items in pages:
            middle = page.rect.width / 2
            page_items = []
            for line in lines:
                column = 1 if two_columns and (line["x0"] + line["x1"]) / 2 >= middle else 0
                page_items.append((column, line["y0"], line["x0"], "line", line))
            for image_item in image_items:
                bbox = image_item["bbox"]
                column = 1 if two_columns and bbox.x0 >= middle else 0
                page_items.append((column, bbox.y0, bbox.x0, "image", image_item))
            page_items.sort(key=lambda item: (item[0], item[1], item[2]))

            for column, _y, _x, kind, item in page_items:
                column_rect = _column_rect(page, column) if two_columns else page.rect
                if kind == "image":
                    if current is not None and current["option_count"] < 4:
                        bbox = item["bbox"] & column_rect
                        png = _page_crop(page, bbox)
                        if png:
                            current["parts"][current["target"]].append((png, max(0.6, min(7.8, bbox.width * 2.54 / 72))))
                    continue

                line = item
                text = line["text"]
                question_match = QUESTION_MARKER.match(text)
                if question_match:
                    number = question_match.group(1)
                    if number in seen_numbers:
                        raise ValueError(f"PDFda {number}-savol raqami takrorlangan.")
                    if current is not None:
                        ensure_complete(number)
                    seen_numbers.add(number)
                    current = {"number": number, "option_count": 0, "target": 0, "parts": [[] for _ in range(5)]}
                    parsed_line_start = question_match.end()
                else:
                    if current is None:
                        continue
                    # Pastki kolontitul va bet raqamlari javob matniga qo‘shilmasin.
                    if re.fullmatch(r"\s*\d{1,3}\s*", text) and current["option_count"] == 4:
                        continue
                    parsed_line_start = 0

                markers = [marker for marker in OPTION_MARKER.finditer(text) if marker.start() >= parsed_line_start]
                cursor = parsed_line_start
                if markers:
                    if markers[0].start() > cursor and current is not None:
                        fragment = _segment_crop(page, line, cursor, markers[0].start(), column_rect)
                        if fragment:
                            current["parts"][current["target"]].append(fragment)
                    for marker_index, marker in enumerate(markers):
                        label = marker.group(1).upper().translate(str.maketrans({"А": "A", "Б": "B", "С": "C", "Д": "D"}))
                        expected = current["option_count"] + 1
                        if LABELS.get(label) != expected:
                            raise ValueError(f"{current['number']}-savolda PDF javoblari A), B), C), D) tartibida bo‘lishi kerak.")
                        current["target"] = expected
                        current["option_count"] = expected
                        end_offset = markers[marker_index + 1].start() if marker_index + 1 < len(markers) else len(text)
                        if end_offset > marker.end():
                            fragment = _segment_crop(page, line, marker.end(), end_offset, column_rect)
                            if fragment:
                                current["parts"][current["target"]].append(fragment)
                        cursor = end_offset
                elif len(text) > parsed_line_start and current is not None and current["option_count"] < 4:
                    fragment = _segment_crop(page, line, parsed_line_start, len(text), column_rect) if question_match else _whole_line_crop(page, line, column_rect)
                    if fragment:
                        current["parts"][current["target"]].append(fragment)

        if current is not None:
            ensure_complete("oxirgi")
        if not parsed:
            raise ValueError("PDF ichida raqamlangan savollar topilmadi. Savollar 1. Savol matni shaklida bo‘lishi kerak.")
        return parsed
    finally:
        pdf.close()
