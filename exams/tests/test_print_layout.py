from io import BytesIO
from unittest import TestCase

from docx import Document
from docx.shared import Cm
from exams.services.print_layout import choice_columns, reflow_wide_answer_tables
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from exams.web_views.word_native import build_variant_docx
from exams.services.word_question_parser import parse_questions


class PrintLayoutTests(TestCase):
    def options(self, values):
        doc = Document()
        table = doc.add_table(rows=1, cols=4)
        for cell, value in zip(table.rows[0].cells, values):
            cell.text = value
        return [{"new_label": label, "cell": cell}
                for label, cell in zip("ABCD", table.rows[0].cells)]

    def test_choices_use_available_space(self):
        self.assertEqual(choice_columns(self.options(["1", "2", "3", "4"]), 240), 4)
        self.assertEqual(choice_columns(self.options(["a" * 12] * 4), 240), 2)
        self.assertEqual(choice_columns(self.options(["a" * 50] * 4), 240), 1)

    def test_generated_page_is_a4(self):
        source = Document()
        source.add_paragraph("1. Hisoblang. A) 1 B) 2 C) 3 D) 4")
        stream = BytesIO()
        source.save(stream)
        stream.seek(0)
        questions = parse_questions(stream)
        questions[0]["correct_original_label"] = "B"
        output, rows = build_variant_docx("Test", 1, questions, False, False, False)
        result = Document(output)
        self.assertAlmostEqual(result.sections[-1].page_width.cm, 21, places=2)
        self.assertAlmostEqual(result.sections[-1].page_height.cm, 29.7, places=2)
        self.assertEqual(rows[0]["correct_answer"], "B")
        self.assertEqual(len(result.tables[0].columns), 4)

    def test_saved_wide_equations_move_to_separate_lines(self):
        document = Document()
        document.add_paragraph("18. Ko‘paytuvchilarga ajrating")
        table = document.add_table(rows=2, cols=2)
        for label, cell in zip("ABCD", [c for row in table.rows for c in row.cells]):
            cell.text = label + ") "
            math = OxmlElement("m:oMath")
            run = OxmlElement("m:r")
            text = OxmlElement("m:t")
            text.text = "(a+b-3)(a+b+3)(a+b-3)(a+b+3)(a+b-3)(a+b+3)"
            run.append(text)
            math.append(run)
            cell.paragraphs[0]._p.append(math)
        original = BytesIO()
        document.save(original)
        result = Document(BytesIO(reflow_wide_answer_tables(original.getvalue())))
        self.assertEqual(len(result.tables), 0)
        self.assertEqual([p.text.strip() for p in result.paragraphs[1:]], ["A)", "B)", "C)", "D)"])
        self.assertEqual(len(result.element.xpath(".//m:oMath")), 4)

    def test_short_equations_share_rows_and_keep_math(self):
        doc = Document()
        doc.add_paragraph("6. Hisoblang")
        for label in "ABCD":
            p = doc.add_paragraph(label + ") ")
            math = OxmlElement("m:oMath")
            fraction = OxmlElement("m:f")
            for tag, value in (("num", "1"), ("den", "4")):
                part = OxmlElement("m:" + tag)
                run = OxmlElement("m:r")
                t = OxmlElement("m:t")
                t.text = value
                run.append(t)
                part.append(run)
                fraction.append(part)
            math.append(fraction)
            p._p.append(math)
        buf = BytesIO()
        doc.save(buf)
        result = Document(BytesIO(reflow_wide_answer_tables(buf.getvalue())))
        self.assertEqual(len(result.tables), 1)
        self.assertEqual(len(result.tables[0].columns), 4)
        self.assertEqual(len(result.element.xpath(".//m:f")), 4)
    def test_parenthesized_equations_use_full_width(self):
        from exams.web_views.word_native import configure_document, start_two_column_questions_section
        doc = Document()
        configure_document(doc)
        start_two_column_questions_section(doc)
        table = doc.add_table(rows=1, cols=4)
        options = []
        for label, cell in zip("ABCD", table.rows[0].cells):
            cell.text = label + ") " + "\u2003\u2003"
            math = OxmlElement("m:oMath")
            for value in ("a-b-3", "a-b+3"):
                delimiter = OxmlElement("m:d")
                expr = OxmlElement("m:e")
                run = OxmlElement("m:r")
                text = OxmlElement("m:t")
                text.text = value
                run.append(text)
                expr.append(run)
                delimiter.append(expr)
                math.append(delimiter)
            cell.paragraphs[0]._p.append(math)
            options.append({"new_label": label, "cell": cell})
        self.assertEqual(choice_columns(options, 240), 1)
        out = BytesIO()
        doc.save(out)
        result = Document(BytesIO(reflow_wide_answer_tables(out.getvalue())))
        self.assertEqual(len(result.tables), 0)
        self.assertEqual(len(result.element.xpath(".//m:d")), 8)