from django.test import SimpleTestCase
from lxml import etree

from exams.services.libreoffice_math import M, Q, W, fix_math

HEAD = f'xmlns:m="{M}" xmlns:w="{W[1:-1]}"'


def run(text):
    return "".join(f"<m:r><m:t>{letter}</m:t></m:r>" for letter in text)


def fixed(formula):
    root = etree.fromstring(f"<w:p {HEAD}><m:oMath>{formula}</m:oMath></w:p>")
    fix_math(root)
    return root


def tokens(root):
    return [("".join(r.itertext()), r.find(Q + "rPr/" + Q + "nor") is not None) for r in root.iter(Q + "r")]


class LibreOfficeMathTests(SimpleTestCase):
    def test_numbers_and_names_stay_together(self):
        self.assertEqual(tokens(fixed(run("AB=0,64-7!"))),
                         [("AB", False), ("=", False), ("0,64", True), ("\u2212", False), ("7!", True)])

    def test_system_has_no_closing_bracket(self):
        root = fixed('<m:d><m:dPr><m:begChr m:val="{"/><m:endChr m:val=""/><m:sepChr m:val=""/><m:grow/></m:dPr>'
                     f"<m:e><m:m><m:mr><m:e>{run('x=2')}</m:e></m:mr></m:m></m:e></m:d>")
        self.assertEqual([etree.QName(i).localname for i in root.find(".//" + Q + "dPr")], ["begChr", "sepChr", "endChr", "grow"])
        self.assertEqual(root.find(".//" + Q + "endChr").get(Q + "val"), "")

    def test_brackets_and_repeating_decimal(self):
        root = fixed(run("0,") + f"<m:d><m:dPr/><m:e>{run('46')}</m:e></m:d>")
        self.assertEqual(tokens(root), [("0,", True), ("(", True), ("46", False), (")", True)])
        tall = fixed(f"<m:d><m:dPr/><m:e><m:f><m:num>{run('1')}</m:num><m:den>{run('2')}</m:den></m:f></m:e></m:d>")
        self.assertIsNotNone(tall.find(".//" + Q + "d"))

    def test_power_without_base(self):
        root = fixed(f"<m:sSup><m:e/><m:sup>{run('2')}</m:sup></m:sSup>")
        self.assertIsNone(root.find(".//" + Q + "oMath"))
        self.assertEqual(root.find(f"{W}r/{W}rPr/{W}vertAlign").get(W + "val"), "superscript")
        self.assertEqual("".join(root.itertext()), "2")

    def test_sign_without_a_neighbour_is_plain_text(self):
        self.assertEqual(tokens(fixed(run("∗"))), [("∗\u200a", True)])
        self.assertEqual(tokens(fixed(run("=4+"))), [("=\u200a", True), ("4", False), ("\u200a+", True)])
        self.assertEqual(tokens(fixed(run("-4"))), [("−", False), ("4", False)])

    def test_function_name_is_one_upright_word(self):
        name = '<m:r><m:rPr><m:sty m:val="p"/></m:rPr><m:t>sin</m:t></m:r>'
        self.assertEqual(tokens(fixed(name + run("x"))), [("sin", True), ("x", False)])
