"""Word formulalarini LibreOffice to'g'ri chizishi uchun moslaydi. Faqat PDF qilinadigan vaqtinchalik nusxada.

LibreOffice Word formulasini StarMath matniga aylantiradi va unda xato qiladi: yopilmaydigan qavsni ")" bilan yopadi
(tenglamalar sistemasi), asosi bo'sh darajaga (sm²) katakcha chizadi, "0,64" va "ABC" ni bo'lib yozadi.
"""
import os
import re
import zipfile
from copy import deepcopy

from lxml import etree

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
Q = "{%s}" % M
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TALL = tuple(Q + name for name in ("f", "m", "rad", "nary", "eqArr", "limLow", "limUpp"))
# StarMath buyruqlari bilan bir xil bosh harfli so'zlar birlashtirilmaydi
COMMANDS = {"in", "ni", "or", "and", "to", "lt", "gt", "le", "ge", "ll", "gg", "pi", "bar", "hat", "dot", "abs", "sin",
            "cos", "tan", "cot", "exp", "log", "ln", "lg", "div", "sub", "sup", "int", "sum", "lim", "neg", "df", "nospace"}
# Bir tomonida ifoda bo'lmasa, LibreOffice bu belgilar o'rniga "¿" chizadi
SIGNS = set("=<>≤≥≠≈≡±∓×·⋅∙*∗∘:;,/÷→⇒⇔∈∉∪∩⊂⊃∥⊥∣|~")
PREFIXES = set("+-−±∓")
TOKEN = re.compile(r"\d+(?:[.,]\d+)*[%!]*|[A-Z]{2,}|!+|%|.", re.S)


def _run(text, like=None, literal=False):
    """literal: StarMath uni tirnoq ichidagi oddiy matn deb oladi."""
    run = etree.Element(Q + "r")
    if literal:
        etree.SubElement(etree.SubElement(run, Q + "rPr"), Q + "nor")
    elif like is not None and like.find(Q + "rPr") is not None:
        run.append(deepcopy(like.find(Q + "rPr")))
    if like is not None:
        run.extend(deepcopy(child) for child in like if child.tag.endswith("}rPr") and not child.tag.startswith(Q))
    etree.SubElement(run, Q + "t").text = text
    run[-1].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return run


def _upright(run):
    style = run.find(Q + "rPr/" + Q + "sty")
    return style is not None and style.get(Q + "val") == "p"


def _fix_lonely_signs(parent):
    items = [item for item in parent if not item.tag.endswith("Pr")]
    for index, signs in ((0, SIGNS - PREFIXES), (-1, SIGNS | PREFIXES)):
        item = items[index]
        text = "".join(item.itertext()).strip() if item.tag == Q + "r" else ""
        if text and set(text) <= signs and item.find(Q + "rPr/" + Q + "nor") is None:
            # Yolg'iz belgini LibreOffice tirnoqqa olmaydi, yonida ingichka bo'shliq bo'lsa oladi
            text = "\u2217" if text == "*" else text
            new = _run(text + "\u200a" if index == 0 else "\u200a" + text, item, literal=True)
            parent.replace(item, new)
            items[index] = new


def _rewrite(runs, before_bracket):
    text, source = "", []
    for run in runs:
        part = "".join(t.text or "" for t in run.findall(Q + "t"))
        text += part
        source += [run] * len(part)
    result = []
    for match in TOKEN.finditer(text):
        token, like = match.group(), source[match.start()]
        if token == "," and before_bracket and match.end() == len(text) and result and result[-1][0][-1].isdigit():
            result[-1] = (result[-1][0] + ",", result[-1][1], True)  # davriy kasr: 0,(46)
        elif _upright(like) and re.fullmatch("[A-Za-z]+", token):
            if result and result[-1][3:]:
                result[-1] = (result[-1][0] + token, like, True, "name")  # sin, log, tg
            else:
                result.append((token, like, True, "name"))
        elif token == "-":
            result.append(("\u2212", like, False))
        elif token[0].isdigit():
            result.append((token, like, not token.isdigit()))
        elif token[0] in "!%":
            result.append((token, like, True))
        elif len(token) > 1 and token.lower() in COMMANDS:
            result += [(letter, like, False) for letter in token]
        else:
            result.append((token, like, False))
    return [_run(*item[:3]) for item in result]


def _fix_runs(parent):
    group = []
    for child in [*parent, None]:
        plain = (child is not None and child.tag == Q + "r" and child.find(Q + "rPr/" + Q + "nor") is None
                 and all(item.tag == Q + "t" or item.tag.endswith("}rPr") for item in child))
        if plain:
            group.append(child)
            continue
        if group:
            position = parent.index(group[0])
            new = _rewrite(group, child is not None and child.tag == Q + "d")
            for run in group:
                parent.remove(run)
            for offset, run in enumerate(new):
                parent.insert(position + offset, run)
            group = []


def _fix_bracket(bracket):
    settings = bracket.find(Q + "dPr")
    marks = {"begChr": "(", "endChr": ")"}
    for name in marks:
        mark = settings.find(Q + name) if settings is not None else None
        if mark is not None:
            marks[name] = mark.get(Q + "val", "")
    if settings is not None:
        # LibreOffice belgilarni faqat standartdagi tartibda o'qiydi, aks holda yopuvchi qavs doim ")" bo'lib qoladi
        order = [Q + name for name in ("begChr", "sepChr", "endChr", "grow", "shp", "ctrlPr")]
        settings[:] = sorted(settings, key=lambda item: order.index(item.tag) if item.tag in order else len(order))
    content = bracket.findall(Q + "e")
    if (marks["begChr"] + marks["endChr"] in ("()", "[]") and len(content) == 1
            and next(content[0].iter(*TALL), None) is None):
        # Past ifodada LibreOffice qavsni ingichka qilib cho'zadi, oddiy qavs belgisi yaxshiroq
        parent, position = bracket.getparent(), bracket.getparent().index(bracket)
        pieces = [_run(marks["begChr"], literal=True), *content[0], _run(marks["endChr"], literal=True)]
        parent.remove(bracket)
        for offset, piece in enumerate(pieces):
            parent.insert(position + offset, piece)


def _plain_power(formula):
    """"sm" matn, "²" esa asossiz formula bo'lsa, darajani oddiy yuqori indeks qilib yozadi."""
    first = formula[0] if len(formula) else None
    if first is None or first.tag != Q + "sSup" or "".join(first.find(Q + "e").itertext()).strip():
        return
    power = first.find(Q + "sup")
    if any(item.tag != Q + "r" for item in power):
        return
    run = etree.Element(W + "r")
    source = next(formula.iter(W + "rPr"), None)
    style = deepcopy(source) if source is not None else etree.Element(W + "rPr")
    for item in style.findall(W + "vertAlign") + style.findall(W + "i"):
        style.remove(item)
    etree.SubElement(style, W + "vertAlign").set(W + "val", "superscript")
    run.append(style)
    etree.SubElement(run, W + "t").text = "".join(t.text or "" for t in power.iter(Q + "t"))
    formula.addprevious(run)
    formula.remove(first)
    if not len(formula):
        formula.getparent().remove(formula)


def fix_math(root):
    for formula in list(root.iter(Q + "oMath")):
        _plain_power(formula)
        for parent in [formula, *formula.iter()]:
            if parent.find(Q + "r") is not None:
                _fix_runs(parent)
                _fix_lonely_signs(parent)
        for name in ("sSup", "sSub", "sSubSup"):
            for power in formula.iter(Q + name):
                base = power.find(Q + "e")
                if base is not None and not "".join(base.itertext()).strip():
                    for child in list(base):
                        base.remove(child)
                    base.append(_run(" ", literal=True))
        for bracket in list(formula.iter(Q + "d")):
            _fix_bracket(bracket)


def prepare(paths, folder):
    """Formulali fayllarning moslangan nusxalari yo'llarini qaytaradi. Asl fayllarga tegmaydi."""
    result = []
    for path in paths:
        target = os.path.join(folder, os.path.basename(path))
        with zipfile.ZipFile(path) as source, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as copy:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == "word/document.xml" and M.encode() in data:
                    root = etree.fromstring(data)
                    fix_math(root)
                    data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
                copy.writestr(item, data)
        result.append(target)
    return result
