import base64
import hashlib
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from collections import OrderedDict
from copy import deepcopy
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from django.shortcuts import get_object_or_404

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from exams.services.answer_policy import normalize_key, is_full_credit
from exams.models import WordNativeTest, WordNativeVariant


try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont

    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False


try:
    import fitz

    FITZ_AVAILABLE = True
except Exception:
    FITZ_AVAILABLE = False


try:
    import pythoncom
    import win32com.client

    WORD_COM_AVAILABLE = True
except Exception:
    WORD_COM_AVAILABLE = False


try:
    from docx import Document
    from docx.shared import Inches

    DOCX_AVAILABLE = True
except Exception:
    DOCX_AVAILABLE = False


ONLINE_ANSWER_LABELS = ["A", "B", "C", "D"]

REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
IMAGE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"

DOC_XML_PATH = "word/document.xml"
DOC_RELS_PATH = "word/_rels/document.xml.rels"
CONTENT_TYPES_PATH = "[Content_Types].xml"

CELL_RENDER_CACHE = OrderedDict()
VARIANT_BLOCK_CACHE = OrderedDict()


def safe_int(value, default=0):
    try:
        return int(value)
    except Exception:
        return default


def normalize_answer(value):
    if value is None:
        return ""

    text = str(value).strip().upper()
    text = text.replace(")", "").replace(".", "").strip()

    mapping = {
        "A": "A",
        "А": "A",
        "B": "B",
        "Б": "B",
        "C": "C",
        "С": "C",
        "D": "D",
        "Д": "D",
    }

    return mapping.get(text, "")


def local_name(tag):
    if not tag:
        return ""

    tag = str(tag)

    if "}" in tag:
        return tag.split("}", 1)[1]

    return tag


def get_test_or_404(test_id):
    return get_object_or_404(WordNativeTest, id=test_id)


def get_variant_or_404(test, variant_id):
    return get_object_or_404(
        WordNativeVariant,
        id=variant_id,
        native_test=test,
    )


def get_test_title(test):
    return getattr(test, "title", "") or "Test"


def get_test_subject(test):
    return getattr(test, "subject", "") or ""


def get_variant_title(test, variant):
    return f"{get_test_title(test)} — Variant {variant.variant_number}"


def get_answer_key(variant):
    answer_key = getattr(variant, "answer_key", None)

    if isinstance(answer_key, dict):
        return answer_key

    return {}


def get_variant_docx_path(variant):
    candidates = [
        "docx_file",
        "file",
        "document",
        "variant_file",
        "generated_file",
    ]

    for field_name in candidates:
        try:
            file_obj = getattr(variant, field_name, None)

            if file_obj and getattr(file_obj, "path", None):
                path = file_obj.path

                if path and os.path.exists(path):
                    return path
        except Exception:
            continue

    return ""


def get_docx_mtime(path):
    try:
        return os.path.getmtime(path)
    except Exception:
        return 0


def clean_online_text(value):
    text = str(value or "")
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def xml_attr_val(element, default=""):
    if element is None:
        return default

    for key, value in getattr(element, "attrib", {}).items():
        if str(key).endswith("}val") or str(key) == "val":
            return value

    return default


def omml_node_to_text(node):
    if node is None:
        return ""

    name = local_name(getattr(node, "tag", ""))

    if name in {"t", "instrText", "delText"}:
        return node.text or ""

    if name == "tab":
        return "    "

    if name in {"br", "cr"}:
        return "\n"

    if name == "r":
        return "".join(omml_node_to_text(child) for child in node)

    if name in {"oMathPara", "oMath", "e", "box", "bar", "phant", "acc"}:
        return "".join(omml_node_to_text(child) for child in node)

    if name == "d":
        begin_char = "("
        end_char = ")"
        inner = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "dPr":
                for pr in child:
                    pr_name = local_name(getattr(pr, "tag", ""))
                    pr_val = xml_attr_val(pr, "")

                    if pr_name == "begChr" and pr_val:
                        begin_char = pr_val
                    elif pr_name == "endChr" and pr_val:
                        end_char = pr_val

            elif child_name == "e":
                inner += omml_node_to_text(child)

        return f"{begin_char}{inner}{end_char}"

    if name == "f":
        numerator = ""
        denominator = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "num":
                numerator = omml_node_to_text(child)
            elif child_name == "den":
                denominator = omml_node_to_text(child)

        if numerator and denominator:
            return f"({numerator})/({denominator})"

        return numerator or denominator

    if name == "sSup":
        base = ""
        sup = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "e":
                base = omml_node_to_text(child)
            elif child_name == "sup":
                sup = omml_node_to_text(child)

        if base and sup:
            return f"{base}^{sup}"

        return base or sup

    if name == "sSub":
        base = ""
        sub = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "e":
                base = omml_node_to_text(child)
            elif child_name == "sub":
                sub = omml_node_to_text(child)

        if base and sub:
            return f"{base}_{sub}"

        return base or sub

    if name == "sSubSup":
        base = ""
        sub = ""
        sup = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "e":
                base = omml_node_to_text(child)
            elif child_name == "sub":
                sub = omml_node_to_text(child)
            elif child_name == "sup":
                sup = omml_node_to_text(child)

        if base and sub and sup:
            return f"{base}_{sub}^{sup}"

        if base and sub:
            return f"{base}_{sub}"

        if base and sup:
            return f"{base}^{sup}"

        return base or sub or sup

    if name == "rad":
        degree = ""
        expression = ""

        for child in node:
            child_name = local_name(getattr(child, "tag", ""))

            if child_name == "deg":
                degree = omml_node_to_text(child)
            elif child_name == "e":
                expression = omml_node_to_text(child)

        if degree:
            return f"root[{degree}]({expression})"

        return f"√({expression})"

    if name in {"begChr", "endChr", "chr"}:
        return xml_attr_val(node, "")

    return "".join(omml_node_to_text(child) for child in node)


def normalize_formula_spacing(text):
    text = str(text or "")

    replacements = {
        "−": "-",
        "–": "-",
        "—": "-",
        "∙": "·",
        "⋅": "·",
        "*": "·",
    }

    for source, target in replacements.items():
        text = text.replace(source, target)

    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*=\s*", " = ", text)
    text = re.sub(r"\s*\+\s*", " + ", text)
    text = re.sub(r"\s*-\s*", " - ", text)
    text = re.sub(r"\s*·\s*", " · ", text)
    text = text.replace("( ", "(").replace(" )", ")")
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def element_text(element):
    if element is None:
        return ""

    text = omml_node_to_text(element)
    text = normalize_formula_spacing(text)
    return clean_online_text(text)


def is_question_start(text):
    match = re.match(r"^\s*(\d{1,3})[\.\)]\s*", text or "")

    if not match:
        return None

    number = safe_int(match.group(1))

    if number <= 0:
        return None

    return number


def is_option_start(text):
    match = re.match(r"^\s*([A-DАБСД])[\)\.]\s*", text or "", flags=re.IGNORECASE)

    if not match:
        return ""

    return normalize_answer(match.group(1))


def collect_document_body_elements(document):
    elements = []

    try:
        body = document._body._element
    except Exception:
        return elements

    for child in list(body):
        name = local_name(getattr(child, "tag", ""))

        if name in {"p", "tbl"}:
            text = element_text(child)

            if text:
                elements.append(
                    {
                        "element": child,
                        "text": text,
                    }
                )

    return elements


def option_table_cells(table):
    """Javoblar bir qatorda (jadvalda) bo'lsa, har bir katakni alohida javob qatori qilib beradi."""
    items = []
    for cell in table.iter():
        if local_name(getattr(cell, "tag", "")) != "tc":
            continue
        for child in cell:
            if local_name(getattr(child, "tag", "")) in {"p", "tbl"}:
                text = element_text(child)
                if text:
                    items.append({"element": child, "text": text})

    labels = {is_option_start(item["text"]) for item in items} - {""}
    return items if len(labels) >= 2 and is_option_start(items[0]["text"]) else None


def is_plain_text(elements):
    """Formula, rasm, jadval, daraja va indeks bo'lmasa, matnni rasmga aylantirish shart emas."""
    special = {"oMath", "drawing", "pict", "object", "tbl", "vertAlign", "sym", "br"}
    return not any(local_name(getattr(node, "tag", "")) in special for element in elements for node in element.iter())


def parse_variant_docx_blocks(variant):
    path = get_variant_docx_path(variant)

    if not path:
        return []

    mtime = get_docx_mtime(path)
    cache_key = f"{variant.id}:{path}:{mtime}"

    cached = VARIANT_BLOCK_CACHE.get(cache_key)

    if cached is not None:
        return cached

    if not DOCX_AVAILABLE:
        return []

    try:
        document = Document(path)
    except Exception:
        return []

    part = document.part
    body_items = []
    for item in collect_document_body_elements(document):
        is_table = local_name(getattr(item["element"], "tag", "")) == "tbl"
        body_items.extend((is_table and option_table_cells(item["element"])) or [item])

    questions = []
    current_question = None
    current_option = None

    for item in body_items:
        text = item["text"]
        element = item["element"]

        question_number = is_question_start(text)
        option_label = is_option_start(text)

        # Savol ichidagi "1) ... 2) ..." ro'yxati yangi savol emas: yangisi javoblardan keyin va tartib bilan keladi.
        if question_number and current_question and (
            question_number <= current_question["number"] or len(current_question["options"]) < 2
        ):
            question_number = None

        if question_number:
            if current_question:
                questions.append(current_question)

            current_question = {
                "number": question_number,
                "part": part,
                "question_elements": [element],
                "options": [],
            }
            current_option = None
            continue

        if option_label and current_question:
            current_option = {
                "label": option_label,
                "elements": [element],
            }
            current_question["options"].append(current_option)
            continue

        if current_question and current_option:
            current_option["elements"].append(element)
            continue

        if current_question:
            current_question["question_elements"].append(element)

    if current_question:
        questions.append(current_question)

    filtered = []

    for question in questions:
        labels = [
            option.get("label")
            for option in question.get("options", [])
        ]

        if question.get("number") and any(label in ONLINE_ANSWER_LABELS for label in labels):
            filtered.append(question)

    filtered.sort(key=lambda item: item["number"])

    VARIANT_BLOCK_CACHE[cache_key] = filtered

    while len(VARIANT_BLOCK_CACHE) > 20:
        first_key = next(iter(VARIANT_BLOCK_CACHE.keys()))
        VARIANT_BLOCK_CACHE.pop(first_key, None)

    return filtered


def variant_question_map(variant):
    questions = parse_variant_docx_blocks(variant)
    return {question["number"]: question for question in questions}


def get_question_numbers_from_variant(variant):
    parsed = parse_variant_docx_blocks(variant)

    if parsed:
        return [question["number"] for question in parsed]

    answer_key = get_answer_key(variant)
    numbers = []

    for key in answer_key.keys():
        number = safe_int(key)

        if number:
            numbers.append(number)

    return sorted(set(numbers))


def clone_elements(elements):
    return [deepcopy(element) for element in elements]


def first_text_nodes(element):
    for child in element.iter():
        if local_name(getattr(child, "tag", "")) == "t":
            yield child


def strip_question_number_from_first_element(elements, question_number):
    cloned = clone_elements(elements)

    pattern = re.compile(rf"^\s*{question_number}[\.\)]\s*")

    for element in cloned:
        for text_node in first_text_nodes(element):
            original = text_node.text or ""
            changed = pattern.sub("", original, count=1)

            if changed != original:
                text_node.text = changed
                return cloned

    return cloned


def strip_option_label_from_first_element(elements, label):
    cloned = clone_elements(elements)

    escaped_label = re.escape(str(label))
    pattern = re.compile(rf"^\s*{escaped_label}[\)\.]\s*", flags=re.IGNORECASE)

    for element in cloned:
        for text_node in first_text_nodes(element):
            original = text_node.text or ""
            changed = pattern.sub("", original, count=1)

            if changed != original:
                text_node.text = changed
                return cloned

    return cloned


def get_font_path():
    candidates = [
        r"C:\Windows\Fonts\cambriamath.ttf",
        r"C:\Windows\Fonts\cambria.ttc",
        r"C:\Windows\Fonts\cambria.ttf",
        r"C:\Windows\Fonts\times.ttf",
        r"C:\Windows\Fonts\georgia.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf",
    ]

    for path in candidates:
        if os.path.exists(path):
            return path

    return None


def load_font(size=28):
    if not PIL_AVAILABLE:
        return None

    font_path = get_font_path()

    if font_path:
        try:
            return ImageFont.truetype(font_path, size=size)
        except Exception:
            pass

    try:
        return ImageFont.load_default()
    except Exception:
        return None


def text_size(draw, text, font):
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        return draw.textlength(text, font=font), 24


def wrap_single_line(draw, line, font, max_width):
    line = str(line or "")

    if not line:
        return [""]

    words = line.split(" ")
    wrapped = []
    current = ""

    for word in words:
        candidate = word if not current else f"{current} {word}"
        width, _ = text_size(draw, candidate, font)

        if width <= max_width:
            current = candidate
            continue

        if current:
            wrapped.append(current)

        word_width, _ = text_size(draw, word, font)

        if word_width <= max_width:
            current = word
            continue

        chars = []
        chunk = ""

        for char in word:
            candidate_chunk = chunk + char
            chunk_width = text_size(draw, candidate_chunk, font)[0]

            if chunk_width <= max_width:
                chunk = candidate_chunk
            else:
                if chunk:
                    chars.append(chunk)
                chunk = char

        if chunk:
            chars.append(chunk)

        wrapped.extend(chars[:-1])
        current = chars[-1] if chars else ""

    if current:
        wrapped.append(current)

    return wrapped


def wrap_text(draw, text, font, max_width):
    source_lines = str(text or "").splitlines()
    output_lines = []

    for source_line in source_lines:
        if not source_line.strip():
            output_lines.append("")
            continue

        output_lines.extend(
            wrap_single_line(
                draw=draw,
                line=source_line,
                font=font,
                max_width=max_width,
            )
        )

    return output_lines or [""]


def text_to_png_data_url(text, max_width=1000, font_size=28):
    text = clean_online_text(text)

    if not text or not PIL_AVAILABLE:
        return None

    font = load_font(font_size)

    if font is None:
        return None

    padding_x = 22
    padding_y = 16
    line_gap = 8

    background = (255, 255, 255, 255)
    foreground = (20, 20, 20, 255)

    temp_image = Image.new("RGBA", (max_width, 300), background)
    draw = ImageDraw.Draw(temp_image)

    lines = wrap_text(
        draw=draw,
        text=text,
        font=font,
        max_width=max_width - padding_x * 2,
    )

    line_heights = []

    for line in lines:
        _, height = text_size(draw, line or "A", font)
        line_heights.append(max(height, font_size + 6))

    image_height = (
        padding_y * 2
        + sum(line_heights)
        + line_gap * max(len(lines) - 1, 0)
    )

    image = Image.new("RGBA", (max_width, image_height), background)
    draw = ImageDraw.Draw(image)

    y = padding_y

    for index, line in enumerate(lines):
        draw.text(
            (padding_x, y),
            line,
            font=font,
            fill=foreground,
        )
        y += line_heights[index] + line_gap

    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)

    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")

    return {
        "data_url": f"data:image/png;base64,{encoded}",
        "content_type": "image/png",
        "kind": "rendered_text_fallback",
    }


def element_cache_key(elements):
    raw = []

    for element in elements:
        try:
            raw.append(ET.tostring(element, encoding="utf-8"))
        except Exception:
            raw.append(str(id(element)).encode("utf-8"))

    return hashlib.sha256(b"".join(raw)).hexdigest()


def collect_blip_relation_ids_from_elements(elements):
    relation_ids = []

    for element in elements or []:
        try:
            xml_elements = list(element.iter())
        except Exception:
            continue

        for xml_element in xml_elements:
            if not str(getattr(xml_element, "tag", "")).endswith("}blip"):
                continue

            relation_id = (
                xml_element.get(
                    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
                )
                or xml_element.get(
                    "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}link"
                )
            )

            if relation_id and relation_id not in relation_ids:
                relation_ids.append(relation_id)

    return relation_ids


def append_child_before_sectpr(body, child):
    try:
        if len(body) and local_name(body[-1].tag) == "sectPr":
            body.insert(len(body) - 1, child)
        else:
            body.append(child)
    except Exception:
        body.append(child)


def build_temp_docx_from_elements(elements, output_path):
    document = Document()
    wide = any(local_name(getattr(node, "tag", "")) in {"drawing", "pict", "object", "tbl"}
               for element in elements for node in element.iter())

    for section in document.sections:
        if not wide:
            section.page_width = Inches(4.6)  # telefonda matn mayda bo'lib qolmasligi uchun
        section.top_margin = Inches(0.15)
        section.bottom_margin = Inches(0.15)
        section.left_margin = Inches(0.2)
        section.right_margin = Inches(0.2)

    body = document._body._element

    for child in list(body):
        if local_name(child.tag) == "p":
            body.remove(child)

    added = False

    for element in elements:
        name = local_name(getattr(element, "tag", ""))

        if name in {"p", "tbl"}:
            append_child_before_sectpr(body, deepcopy(element))
            added = True

    if not added:
        paragraph = document.add_paragraph()
        paragraph.add_run("")

    document.save(output_path)


def content_type_to_extension(content_type, fallback="png"):
    content_type = str(content_type or "").lower()

    mapping = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/gif": "gif",
        "image/bmp": "bmp",
        "image/tiff": "tif",
        "image/x-emf": "emf",
        "image/x-wmf": "wmf",
        "image/svg+xml": "svg",
    }

    return mapping.get(content_type, fallback)


def add_content_type_default(root, extension, content_type):
    for child in root:
        if local_name(child.tag) != "Default":
            continue

        if child.attrib.get("Extension", "").lower() == extension.lower():
            return

    default_el = ET.Element(f"{{{CONTENT_TYPES_NS}}}Default")
    default_el.set("Extension", extension)
    default_el.set("ContentType", content_type)
    root.append(default_el)


def patch_docx_image_relationships_for_elements(docx_path, elements, part):
    relation_ids = collect_blip_relation_ids_from_elements(elements)

    if not relation_ids:
        return

    image_entries = []
    replace_map = {}

    for index, old_rid in enumerate(relation_ids, start=1):
        try:
            image_part = part.related_parts[old_rid]
            blob = image_part.blob
            content_type = (
                getattr(image_part, "content_type", "image/png")
                or "image/png"
            )
            partname = str(getattr(image_part, "partname", ""))
        except Exception:
            continue

        if not blob:
            continue

        extension = content_type_to_extension(content_type)

        if "." in partname:
            extension = partname.rsplit(".", 1)[-1].lower()

        new_rid = f"rIdOnlineImage{index}"
        media_name = f"word/media/online_image_{index}.{extension}"

        replace_map[old_rid] = new_rid

        image_entries.append(
            {
                "rid": new_rid,
                "media_name": media_name,
                "target": f"media/online_image_{index}.{extension}",
                "blob": blob,
                "content_type": content_type,
                "extension": extension,
            }
        )

    if not image_entries:
        return

    temp_path = docx_path + ".patched"

    with ZipFile(docx_path, "r") as zin:
        doc_xml = zin.read(DOC_XML_PATH).decode("utf-8")

        for old_rid, new_rid in replace_map.items():
            doc_xml = doc_xml.replace(
                f'r:embed="{old_rid}"',
                f'r:embed="{new_rid}"',
            )
            doc_xml = doc_xml.replace(
                f'r:link="{old_rid}"',
                f'r:link="{new_rid}"',
            )

        try:
            rels_root = ET.fromstring(zin.read(DOC_RELS_PATH))
        except Exception:
            rels_root = ET.Element(f"{{{REL_NS}}}Relationships")

        existing_ids = {
            child.attrib.get("Id")
            for child in rels_root
            if local_name(child.tag) == "Relationship"
        }

        for item in image_entries:
            rid = item["rid"]
            counter = 2

            while rid in existing_ids:
                rid = f"{item['rid']}_{counter}"
                counter += 1

            existing_ids.add(rid)

            rel_el = ET.Element(f"{{{REL_NS}}}Relationship")
            rel_el.set("Id", rid)
            rel_el.set("Type", IMAGE_REL_TYPE)
            rel_el.set("Target", item["target"])
            rels_root.append(rel_el)

            if rid != item["rid"]:
                doc_xml = doc_xml.replace(
                    f'r:embed="{item["rid"]}"',
                    f'r:embed="{rid}"',
                )
                doc_xml = doc_xml.replace(
                    f'r:link="{item["rid"]}"',
                    f'r:link="{rid}"',
                )
                item["rid"] = rid

        content_root = ET.fromstring(zin.read(CONTENT_TYPES_PATH))

        for item in image_entries:
            add_content_type_default(
                root=content_root,
                extension=item["extension"],
                content_type=item["content_type"],
            )

        skipped = {
            DOC_XML_PATH,
            DOC_RELS_PATH,
            CONTENT_TYPES_PATH,
        }

        with ZipFile(temp_path, "w", ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                if info.filename in skipped:
                    continue

                zout.writestr(info, zin.read(info))

            zout.writestr(DOC_XML_PATH, doc_xml.encode("utf-8"))
            zout.writestr(
                DOC_RELS_PATH,
                ET.tostring(
                    rels_root,
                    encoding="utf-8",
                    xml_declaration=True,
                ),
            )
            zout.writestr(
                CONTENT_TYPES_PATH,
                ET.tostring(
                    content_root,
                    encoding="utf-8",
                    xml_declaration=True,
                ),
            )

            for item in image_entries:
                zout.writestr(item["media_name"], item["blob"])

    os.replace(temp_path, docx_path)


def convert_docx_files_with_word(pairs):
    """[(docx, pdf), ...]: Word bir marta ochiladi, chunki ishga tushishi eng ko'p vaqt oladi."""
    if not WORD_COM_AVAILABLE:
        # Linux serverda Word yo'q, o'rnida LibreOffice.
        from exams.services.word_native_zip_builder import _convert_docx_paths_with_libreoffice
        if not pairs:
            return True
        folder = os.path.join(os.path.dirname(pairs[0][1]), "pdf")
        os.makedirs(folder, exist_ok=True)
        _convert_docx_paths_with_libreoffice([docx_path for docx_path, _ in pairs], folder)
        for docx_path, pdf_path in pairs:
            made = os.path.join(folder, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
            if os.path.exists(made):
                os.replace(made, pdf_path)
        return all(os.path.exists(pdf_path) for _, pdf_path in pairs)

    pythoncom.CoInitialize()

    word = None
    doc = None

    try:
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0

        for docx_path, pdf_path in pairs:
            doc = word.Documents.Open(
                os.path.abspath(docx_path),
                ReadOnly=True,
                AddToRecentFiles=False,
            )

            doc.ExportAsFixedFormat(
                OutputFileName=os.path.abspath(pdf_path),
                ExportFormat=17,
                OpenAfterExport=False,
                OptimizeFor=0,
                Range=0,
                From=1,
                To=1,
                Item=0,
                IncludeDocProps=True,
                KeepIRM=True,
                CreateBookmarks=0,
                DocStructureTags=True,
                BitmapMissingFonts=True,
                UseISO19005_1=False,
            )
            doc.Close(False)
            doc = None

        return all(os.path.exists(pdf_path) for _, pdf_path in pairs)

    except Exception:
        return False

    finally:
        try:
            if doc is not None:
                doc.Close(False)
        except Exception:
            pass

        try:
            if word is not None:
                word.Quit()
        except Exception:
            pass

        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass


def convert_docx_to_pdf_with_word(docx_path, pdf_path):
    return convert_docx_files_with_word([(docx_path, pdf_path)])


def crop_white_margins(image, margin=8):
    if not PIL_AVAILABLE:
        return image

    if image.mode != "RGB":
        image = image.convert("RGB")

    background = Image.new("RGB", image.size, "white")
    diff = ImageChops.difference(image, background)
    mask = diff.convert("L").point(lambda pixel: 255 if pixel > 12 else 0)
    bbox = mask.getbbox()

    if not bbox:
        return image

    left, top, right, bottom = bbox

    left = max(left - margin, 0)
    top = max(top - margin, 0)
    right = min(right + margin, image.size[0])
    bottom = min(bottom + margin, image.size[1])

    return image.crop((left, top, right, bottom))


def render_pdf_first_page_to_data_url(pdf_path):
    if not FITZ_AVAILABLE or not PIL_AVAILABLE:
        return None

    try:
        pdf = fitz.open(pdf_path)
        page = pdf.load_page(0)

        matrix = fitz.Matrix(3.0, 3.0)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)

        image_bytes = pixmap.tobytes("png")
        pdf.close()

        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        image = crop_white_margins(image, margin=10)

        buffer = BytesIO()
        image.save(buffer, format="PNG", optimize=True)

        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")

        return {
            "data_url": f"data:image/png;base64,{encoded}",
            "content_type": "image/png",
            "kind": "word_rendered_elements",
        }

    except Exception:
        return None


def render_elements_with_word_to_data_url(elements, part):
    if not (
        DOCX_AVAILABLE
        and FITZ_AVAILABLE
        and PIL_AVAILABLE
    ):
        return None

    cache_key = element_cache_key(elements)

    if cache_key in CELL_RENDER_CACHE:
        return CELL_RENDER_CACHE[cache_key]

    with tempfile.TemporaryDirectory() as temp_dir:
        docx_path = os.path.join(temp_dir, "block.docx")
        pdf_path = os.path.join(temp_dir, "block.pdf")

        try:
            build_temp_docx_from_elements(elements, docx_path)
            patch_docx_image_relationships_for_elements(docx_path, elements, part)
        except Exception:
            return None

        converted = convert_docx_to_pdf_with_word(docx_path, pdf_path)

        if not converted:
            return None

        rendered = render_pdf_first_page_to_data_url(pdf_path)

        if rendered:
            CELL_RENDER_CACHE[cache_key] = rendered

            while len(CELL_RENDER_CACHE) > 300:
                CELL_RENDER_CACHE.popitem(last=False)

            return rendered

    return None


def prerender_elements(groups, part):
    """Bitta savolning matni va javoblarini Wordni bir marta ochib rasmga aylantiradi (keshga)."""
    if not (DOCX_AVAILABLE and FITZ_AVAILABLE and PIL_AVAILABLE):
        return
    waiting = {element_cache_key(elements): elements for elements in groups if elements and not is_plain_text(elements)}
    waiting = {key: elements for key, elements in waiting.items() if key not in CELL_RENDER_CACHE}
    if len(waiting) < 2:
        return

    with tempfile.TemporaryDirectory() as temp_dir:
        pairs = {}
        for index, (key, elements) in enumerate(waiting.items()):
            docx_path = os.path.join(temp_dir, f"block{index}.docx")
            try:
                build_temp_docx_from_elements(elements, docx_path)
                patch_docx_image_relationships_for_elements(docx_path, elements, part)
            except Exception:
                continue
            pairs[key] = (docx_path, os.path.join(temp_dir, f"block{index}.pdf"))
        convert_docx_files_with_word(list(pairs.values()))
        for key, (_, pdf_path) in pairs.items():
            rendered = render_pdf_first_page_to_data_url(pdf_path) if os.path.exists(pdf_path) else None
            if rendered:
                CELL_RENDER_CACHE[key] = rendered


def content_from_elements_as_image(elements, part, fallback_text=""):
    if is_plain_text(elements):
        text = clean_online_text("\n".join(element_text(element) for element in elements))
        if text:
            return {"text": text, "images": []}

    rendered = render_elements_with_word_to_data_url(elements, part)

    if rendered:
        return {
            "text": "",
            "images": [rendered],
        }

    joined_text = "\n".join(element_text(element) for element in elements)
    joined_text = clean_online_text(joined_text or fallback_text)

    fallback = text_to_png_data_url(joined_text)

    if fallback:
        return {
            "text": "",
            "images": [fallback],
        }

    return {
        "text": joined_text,
        "images": [],
    }


def build_question_shell(variant, question_number):
    answer_key = get_answer_key(variant)
    correct_answer = normalize_key(answer_key.get(str(question_number)))

    return {
        "number": question_number,
        "online_ready": bool(question_number and correct_answer),
        "loaded": False,
    }


def build_question_detail(test, variant, question_number):
    answer_key = get_answer_key(variant)
    correct_answer = normalize_key(answer_key.get(str(question_number)))

    question_map = variant_question_map(variant)
    block = question_map.get(question_number)

    if not block:
        return {
            "number": question_number,
            "content": {
                "text": f"{question_number}-savol",
                "images": [],
            },
            "options": [
                {
                    "label": label,
                    "content": {
                        "text": label,
                        "images": [],
                    },
                }
                for label in ONLINE_ANSWER_LABELS
            ],
            "correct_answer": correct_answer,
            "online_ready": bool(question_number and correct_answer),
            "loaded": True,
        }

    question_elements = strip_question_number_from_first_element(
        block.get("question_elements", []),
        question_number,
    )

    prerender_elements(
        [question_elements]
        + [strip_option_label_from_first_element(option.get("elements", []), option.get("label"))
           for option in block.get("options", [])],
        block["part"],
    )

    content = content_from_elements_as_image(
        elements=question_elements,
        part=block["part"],
        fallback_text=f"{question_number}-savol",
    )

    options = []

    option_map = {
        option["label"]: option
        for option in block.get("options", [])
        if option.get("label")
    }

    for label in ONLINE_ANSWER_LABELS:
        option = option_map.get(label)

        if not option:
            continue

        option_elements = strip_option_label_from_first_element(
            option.get("elements", []),
            label,
        )

        option_content = content_from_elements_as_image(
            elements=option_elements,
            part=block["part"],
            fallback_text=label,
        )

        options.append(
            {
                "label": label,
                "content": option_content,
            }
        )

    if not options:
        options = [
            {
                "label": label,
                "content": {
                    "text": label,
                    "images": [],
                },
            }
            for label in ONLINE_ANSWER_LABELS
        ]

    return {
        "number": question_number,
        "content": content,
        "options": options,
        "correct_answer": correct_answer,
        "online_ready": bool(
            question_number
            and correct_answer
            and len(options) >= 2
        ),
        "loaded": True,
    }


def public_question_detail(question):
    return {
        "number": question["number"],
        "content": question["content"],
        "options": question["options"],
        "online_ready": question.get("online_ready", False),
        "loaded": True,
    }


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_online_variants_api(request, test_id):
    test = get_test_or_404(test_id)
    variants = test.variants.all().order_by("variant_number")

    items = []

    for variant in variants:
        numbers = get_question_numbers_from_variant(variant)
        ready_questions = len(numbers)
        total_questions = len(numbers)

        items.append(
            {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": get_variant_title(test, variant),
                "question_count": total_questions,
                "ready_questions": ready_questions,
                "online_ready": bool(
                    total_questions
                    and ready_questions == total_questions
                ),
            }
        )

    return Response(
        {
            "test": {
                "id": test.id,
                "title": get_test_title(test),
                "subject": get_test_subject(test),
                "question_count": getattr(test, "question_count", 0),
                "variant_count": getattr(test, "variant_count", len(items)),
            },
            "variants": items,
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_online_variant_api(request, test_id, variant_id):
    test = get_test_or_404(test_id)
    variant = get_variant_or_404(test, variant_id)

    numbers = get_question_numbers_from_variant(variant)

    questions = [
        build_question_shell(variant, number)
        for number in numbers
    ]

    online_ready = bool(questions) and all(
        question.get("online_ready")
        for question in questions
    )

    return Response(
        {
            "test": {
                "id": test.id,
                "title": get_test_title(test),
                "subject": get_test_subject(test),
                "question_count": len(questions),
            },
            "variant": {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": get_variant_title(test, variant),
                "question_count": len(questions),
                "online_ready": online_ready,
            },
            "questions": questions,
            "message": (
                "Online savollar tayyor."
                if online_ready
                else "Bu variantda javob kaliti to'liq emas."
            ),
        }
    )


@api_view(["GET"])
@permission_classes([AllowAny])
def word_native_online_question_api(request, test_id, variant_id, question_number):
    test = get_test_or_404(test_id)
    variant = get_variant_or_404(test, variant_id)

    answer_key = get_answer_key(variant)

    if str(question_number) not in answer_key:
        return Response(
            {
                "detail": f"{question_number}-savol javob kalitida topilmadi.",
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    question = build_question_detail(
        test=test,
        variant=variant,
        question_number=question_number,
    )

    if not question.get("online_ready"):
        return Response(
            {
                "detail": f"{question_number}-savol online formatga tayyor emas.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "test": {
                "id": test.id,
                "title": get_test_title(test),
                "subject": get_test_subject(test),
            },
            "variant": {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": get_variant_title(test, variant),
            },
            "question": public_question_detail(question),
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def word_native_online_submit_api(request, test_id, variant_id):
    test = get_test_or_404(test_id)
    variant = get_variant_or_404(test, variant_id)

    from exams.services.word_answer_keys import variant_key_ready, PENDING_MESSAGE
    if not variant_key_ready(variant):
        return Response({"detail": PENDING_MESSAGE}, status=400)
    answer_key = get_answer_key(variant)
    numbers = get_question_numbers_from_variant(variant)

    if not numbers:
        return Response(
            {
                "detail": "Bu variant bo'yicha savollar topilmadi.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    payload_answers = request.data.get("answers", {})

    if not isinstance(payload_answers, dict):
        return Response(
            {
                "detail": "answers object formatida yuborilishi kerak.",
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    total = len(numbers)
    correct_count = 0
    wrong_count = 0
    blank_count = 0
    details = []

    for number in numbers:
        key = str(number)

        selected_answer = normalize_answer(payload_answers.get(key))
        correct_answer = normalize_key(answer_key.get(key))

        if is_full_credit(correct_answer):
            result_status = "correct"
            correct_count += 1
        elif not selected_answer:
            result_status = "blank"
            blank_count += 1
        elif selected_answer == correct_answer:
            result_status = "correct"
            correct_count += 1
        else:
            result_status = "wrong"
            wrong_count += 1

        details.append(
            {
                "number": number,
                "selected_answer": selected_answer,
                "correct_answer": correct_answer,
                "status": result_status,
            }
        )

    score_percent = round((correct_count / total) * 100, 2) if total else 0

    return Response(
        {
            "test": {
                "id": test.id,
                "title": get_test_title(test),
                "subject": get_test_subject(test),
            },
            "variant": {
                "id": variant.id,
                "variant_number": variant.variant_number,
                "title": get_variant_title(test, variant),
            },
            "summary": {
                "total_questions": total,
                "correct_count": correct_count,
                "wrong_count": wrong_count,
                "blank_count": blank_count,
                "score_percent": score_percent,
            },
            "details": details,
        }
    )