from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from docx import Document
from docx.shared import Pt
from pypdf import PdfReader
from reportlab.pdfgen import canvas

from exams.services.print_fit import compact_question_docx
from exams.services.word_native_zip_builder import prepare_print_question_parts


def pdf_pages(*labels):
    out = BytesIO()
    pdf = canvas.Canvas(out)
    for label in labels:
        pdf.drawString(40, 700, label)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def sample_docx():
    doc = Document()
    doc.add_paragraph("1. Savol")
    doc.add_paragraph("A) Javob")
    out = BytesIO()
    doc.save(out)
    return out.getvalue()


class PrintFitTests(TestCase):
    def test_compact_copy_preserves_text_and_original(self):
        original = sample_docx()
        result = compact_question_docx(original, 10.5)
        self.assertEqual([p.text for p in Document(BytesIO(result)).paragraphs],
                         ["1. Savol", "A) Javob"])
        self.assertNotEqual(original, result)

    @patch("exams.services.word_native_zip_builder.convert_docx_items_to_pdf_bytes")
    def test_only_overflow_is_reconverted(self, convert):
        convert.return_value = ({"second": pdf_pages("Q1", "Q2")}, "")
        keys = [(1, "first", False), (2, "second", False)]
        sources = [{"key": key, "docx_bytes": sample_docx()} for key in ("first", "second")]
        parts = prepare_print_question_parts(keys, {
            "first": pdf_pages("a", "b"), "second": pdf_pages("a", "b", "c")
        }, sources)
        self.assertEqual([item["key"] for item in convert.call_args.args[0]], ["second"])
        self.assertEqual([len(PdfReader(BytesIO(data)).pages) for _, data in parts], [2, 2])

    @patch("exams.services.word_native_zip_builder.convert_docx_items_to_pdf_bytes")
    def test_never_drops_overflow(self, convert):
        convert.return_value = ({"first": pdf_pages("a", "b", "c")}, "")
        with self.assertRaisesRegex(ValueError, "yo‘qotilmasligi"):
            prepare_print_question_parts([(1, "first", False)],
                {"first": pdf_pages("a", "b", "c")},
                [{"key": "first", "docx_bytes": sample_docx()}])
