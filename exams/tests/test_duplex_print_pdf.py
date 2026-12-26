from io import BytesIO
from unittest import TestCase

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from exams.services.word_native_pdf_export import make_print_variant_pdf, merge_question_pdfs


def pages(*labels):
    out = BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    for label in labels:
        pdf.drawString(40, 800, label)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


class DuplexPrintPdfTests(TestCase):
    def test_order_and_blank_back(self):
        first = make_print_variant_pdf(pages("Q1", "Q2"), pages("Sheet 1"), 1)
        second = make_print_variant_pdf(pages("Q3"), pages("Sheet 2"), 2)
        combined = merge_question_pdfs([(1, first), (2, second)])
        texts = [p.extract_text().strip() for p in PdfReader(BytesIO(combined)).pages]
        self.assertEqual(texts, ["Q1", "Q2", "Sheet 1", "", "Q3", "", "Sheet 2", ""])

    def test_never_discards_extra_question_pages(self):
        with self.assertRaisesRegex(ValueError, "2 betga"):
            make_print_variant_pdf(pages("Q1", "Q2", "Q3"), pages("Sheet"), 1)
