from tempfile import TemporaryDirectory
from pathlib import Path

import fitz
from django.test import SimpleTestCase

from exams.services.pdf_question_parser import parse_questions_from_pdf


class PdfQuestionTests(SimpleTestCase):
    def parse(self, draw, pages=1):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.pdf"
            with fitz.open() as pdf:
                for number in range(pages):
                    draw(pdf.new_page(), number)
                pdf.save(path)
            return parse_questions_from_pdf(str(path))

    def texts(self, question):
        return [question["question_cell"].text] + [option["cell"].text for option in question["options"]]

    def test_plain_questions_become_text(self):
        def draw(page, _number):
            for y, line in enumerate(["Matematika testi", "1. Nechta 1) tub 2) toq son bor?", "A) 3 B) 12 C) 7", "D) 9",
                                      "2.Yig'indini toping: 2.5 + 1 A)19 B)15 C)12 D)9"]):
                page.insert_text((50, 60 + y * 18), line, fontsize=11)
        first, second = self.parse(draw)
        self.assertEqual(self.texts(first), ["Nechta 1) tub 2) toq son bor?", "3", "12", "7", "9"])
        self.assertEqual(self.texts(second), ["Yig'indini toping: 2.5 + 1", "19", "15", "12", "9"])
        self.assertEqual(second["source_number"], "2")

    def test_two_columns_are_read_top_to_bottom(self):
        def draw(page, _number):
            for column, start in ((50, 1), (320, 5)):
                for i in range(4):
                    page.insert_text((column, 80 + i * 60), f"{start + i}. Savol matni qanday {start + i}?", fontsize=11)
                    page.insert_text((column, 98 + i * 60), "A) 1", fontsize=11)
                    page.insert_text((column + 100, 98 + i * 60), "B) 2", fontsize=11)
                    page.insert_text((column, 116 + i * 60), "C) 3", fontsize=11)
                    page.insert_text((column + 100, 116 + i * 60), f"D) {start + i}", fontsize=11)
        questions = self.parse(draw)
        self.assertEqual([q["source_number"] for q in questions], [str(n) for n in range(1, 9)])
        self.assertEqual(self.texts(questions[4]), ["Savol matni qanday 5?", "1", "2", "3", "5"])

    def test_fraction_stays_one_picture(self):
        def draw(page, _number):
            page.insert_text((50, 80), "1. Toping: ", fontsize=11)
            page.insert_text((114, 73), "3", fontsize=11)
            page.draw_line((112, 77), (122, 77), width=0.6)
            page.insert_text((114, 88), "4", fontsize=11)
            page.insert_text((50, 110), "A) 1 B) 2 C) 3 D) 4", fontsize=11)
        question = self.parse(draw)[0]
        self.assertEqual(question["question_cell"].text, "")
        self.assertEqual(len(question["question_cell"]._tc.xpath(".//pic:pic")), 1)
        self.assertEqual(self.texts(question)[1:], ["1", "2", "3", "4"])

    def test_answer_key_after_questions(self):
        def draw(page, _number):
            for y, line in enumerate(["1. Bir?", "A) 1 B) 2 C) 3 D) 4", "2. Ikki?", "A) 1 B) 2 C) 3 D) 4",
                                      "Javoblar", "1 2", "C B"]):
                page.insert_text((50, 60 + y * 20), line, fontsize=11)
        self.assertEqual([q["correct_original_label"] for q in self.parse(draw)], ["C", "B"])

    def test_table(self):
        rows = [["No", "Savol matni", "A", "B", "C", "D", "Javob"]] + [
            [str(n), f"Savol {n}", "1", "2", "3", str(n), "D"] for n in range(1, 9)]
        edges = [40, 70, 250, 310, 370, 430, 490, 550]

        def draw(page, number):
            part = rows[:5] if number == 0 else rows[5:]
            for i, row in enumerate(part):
                for j, value in enumerate(row):
                    page.draw_rect((edges[j], 60 + i * 24, edges[j + 1], 84 + i * 24), width=0.5)
                    page.insert_text((edges[j] + 4, 76 + i * 24), value, fontsize=11)
        questions = self.parse(draw, pages=2)
        self.assertEqual(len(questions), 8)
        self.assertEqual(self.texts(questions[6]), ["Savol 7", "1", "2", "3", "7"])
        self.assertEqual({q["correct_original_label"] for q in questions}, {"D"})

    def test_missing_option_names_the_question(self):
        def draw(page, _number):
            for y, line in enumerate(["1. Bir?", "A) 1 B) 2 C) 3", "2. Ikki?", "A) 1 B) 2 C) 3 D) 4"]):
                page.insert_text((50, 60 + y * 20), line, fontsize=11)
        with self.assertRaisesMessage(ValueError, "1-savolda D) javobi topilmadi"):
            self.parse(draw)

    def test_scanned_pdf_is_refused(self):
        def draw(page, _number):
            pixmap = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 50, 50))
            pixmap.clear_with(200)
            page.insert_image(page.rect, pixmap=pixmap)
        with self.assertRaisesMessage(ValueError, "matn topilmadi"):
            self.parse(draw)
