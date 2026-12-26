from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase
from docx import Document

from exams.api_views import word_native_online as online


class OnlineQuestionTests(SimpleTestCase):
    def test_options_in_a_table_row_and_numbered_lists_inside_a_question(self):
        document = Document()
        document.add_paragraph("Variant 1")
        document.add_paragraph("1. Poytaxt qaysi?")
        cells = document.add_table(1, 4).rows[0].cells
        for cell, text in zip(cells, ("A) Toshkent", "B) Buxoro", "C) Xiva", "D) Nukus")):
            cell.text = text
        document.add_paragraph("2. To‘g‘ri hukmlarni toping.")
        document.add_paragraph("3) uchburchak")
        document.add_paragraph("4) kvadrat")
        for text in ("A) 3", "B) 4", "C) 3 va 4", "D) yo‘q"):
            document.add_paragraph(text)
        document.add_paragraph("3. Jadvalga qarang.")
        document.add_table(1, 2).rows[0].cells[0].text = "narx"
        for text in ("A) 1", "B) 2", "C) 3", "D) 4"):
            document.add_paragraph(text)

        with TemporaryDirectory() as folder:
            path = Path(folder) / "v.docx"
            document.save(path)
            variant = SimpleNamespace(id=-1, answer_key={"1": "A", "2": "C", "3": "D"})
            with patch.object(online, "get_variant_docx_path", return_value=str(path)):
                questions = online.parse_variant_docx_blocks(variant)
                detail = online.build_question_detail(None, variant, 1)

        self.assertEqual([q["number"] for q in questions], [1, 2, 3])
        self.assertEqual([[o["label"] for o in q["options"]] for q in questions], [list("ABCD")] * 3)
        self.assertTrue(detail["online_ready"])
        self.assertEqual(detail["content"]["text"], "Poytaxt qaysi?")
        self.assertEqual([o["content"]["text"] for o in detail["options"]], ["Toshkent", "Buxoro", "Xiva", "Nukus"])
