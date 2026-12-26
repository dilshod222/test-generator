from io import BytesIO
from unittest import TestCase

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm
from PIL import Image

from exams.services.word_question_parser import parse_questions
from exams.web_views.word_native import (
    configure_document, fit_copied_drawings_to_column, start_two_column_questions_section,
)


class WordKeyAndPictureFitTests(TestCase):
    def test_key_and_solutions_after_questions(self):
        document = Document()
        document.add_paragraph("1. Savol A) 1 B) 2 C) 3 D) 4")
        document.add_paragraph("Javoblar kaliti")
        table = document.add_table(rows=2, cols=1)
        table.cell(0, 0).text = "1"
        table.cell(1, 0).text = "C"
        document.add_paragraph("Qisqa yechimlar")
        document.add_paragraph("1. C) Yechim")
        stream = BytesIO()
        document.save(stream)
        stream.seek(0)
        questions = parse_questions(stream)
        self.assertEqual(len(questions), 1)
        self.assertEqual(questions[0]["correct_original_label"], "C")

    def test_wide_picture_fits_column_proportionally(self):
        image = BytesIO()
        Image.new("RGB", (200, 100), "white").save(image, format="PNG")
        image.seek(0)
        document = Document()
        configure_document(document)
        start_two_column_questions_section(document)
        picture = document.add_picture(image, width=Cm(16))
        fit_copied_drawings_to_column(picture._inline.getparent(), document)
        extent = picture._inline.find(qn("wp:extent"))
        width, height = int(extent.get("cx")), int(extent.get("cy"))
        self.assertLess(width, Cm(9))
        self.assertAlmostEqual(width / height, 2, places=2)
