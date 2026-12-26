import os
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from django.test import TestCase
from django.core.files.base import ContentFile
from docx import Document
from docx.shared import Cm
from docx.enum.section import WD_SECTION
from PIL import Image
from reportlab.pdfgen import canvas
from pypdf import PdfReader
from lxml import etree
from docx.oxml import OxmlElement

from exams.tests import test_deferred_answers as fixtures
from exams.services import word_native_zip_builder as builder
from exams.services.word_native_pdf_export import questions_only_docx, valid_pdf, merge_question_pdfs
from exams.services.download_names import native_test_download_name
from exams.web_views.word_native import add_answer_sheet_image_to_docx
from api.views import word_native_zip_download_api


def pdf_bytes(text='test'):
    out = BytesIO(); pdf = canvas.Canvas(out); pdf.drawString(40, 800, text); pdf.showPage(); pdf.save()
    return out.getvalue()


def picture():
    out = BytesIO(); Image.new('RGB', (25, 40), 'white').save(out, format='PNG'); out.seek(0)
    return out


class CombinedPdfTests(TestCase):
    def setUp(self):
        fixtures.DeferredAnswerTests.setUp(self)
        renderer = patch.object(builder, 'render_answer_sheet_image_job', side_effect=lambda job: {
            'variant_number': job['variant_number'], 'image_bytes': picture().getvalue(),
        })
        self.sheet_renderer = renderer.start()
        self.addCleanup(renderer.stop)
    make_test = fixtures.DeferredAnswerTests.make_test

    def with_sheet(self, source):
        doc = Document(BytesIO(source))
        with patch('exams.web_views.word_native.build_answer_sheet_image', return_value=picture()):
            add_answer_sheet_image_to_docx(doc, 1, 1)
        return fixtures.doc_bytes(doc)

    def test_removes_generated_sheet_and_restores_question_section(self):
        test = self.make_test(1)
        data = Path(test.variants.first().docx_file.path).read_bytes()
        original = Document(BytesIO(data))
        with_sheet = self.with_sheet(data)
        cleaned = Document(BytesIO(questions_only_docx(with_sheet)))
        self.assertEqual([p.text for p in cleaned.paragraphs], [p.text for p in original.paragraphs])
        self.assertEqual(len(cleaned.sections), len(original.sections))
        self.assertEqual(len(cleaned.element.xpath('.//w:drawing')), len(original.element.xpath('.//w:drawing')))
        self.assertEqual(cleaned.sections[-1].left_margin, original.sections[-1].left_margin)

    def test_question_picture_is_not_removed(self):
        document = Document(); document.add_paragraph('Savol diagrammasi').add_run().add_picture(picture(), width=Cm(19))
        data = fixtures.doc_bytes(document)
        self.assertEqual(questions_only_docx(data), data)
        test = self.make_test(1)
        question = Document(test.variants.first().docx_file.path)
        question.add_paragraph('Rasmli savol').add_run().add_picture(picture(), width=Cm(6))
        data = fixtures.doc_bytes(question)
        cleaned = Document(BytesIO(questions_only_docx(self.with_sheet(data))))
        self.assertEqual(len(cleaned.element.xpath('.//w:drawing')), 1)
        self.assertIn('Rasmli savol', '\n'.join(p.text for p in cleaned.paragraphs))

    def test_combined_folder_contains_questions_word_pdf_and_separate_sheets(self):
        test = self.make_test(2)
        for variant in test.variants.all():
            path = Path(variant.docx_file.path)
            path.write_bytes(self.with_sheet(path.read_bytes()))
        original_files = {v.pk: Path(v.docx_file.path).read_bytes() for v in test.variants.all()}
        captured = []
        def convert(items):
            captured.extend(items)
            result = {}
            for item in items:
                out = BytesIO()
                pdf = canvas.Canvas(out)
                pdf.drawString(40, 800, item['key']); pdf.showPage()
                if questions_only_docx(item['docx_bytes']) != item['docx_bytes']:
                    pdf.drawString(40, 800, 'original sheet'); pdf.showPage()
                pdf.save()
                result[item['key']] = out.getvalue()
            return result, ''
        with patch.object(builder, 'convert_docx_items_to_pdf_bytes', side_effect=convert):
            output = builder.build_enhanced_zip_from_saved_variants(test)
        self.sheet_renderer.assert_not_called()
        with ZipFile(output) as archive:
            combined = [name for name in archive.namelist() if name.startswith('03_') and not name.endswith('/')]
            def combined_name(label, ext):
                return '03_umumiy_fayllar/' + native_test_download_name(test, label, ext)
            self.assertEqual(set(combined), {
                combined_name('barcha savollar', 'pdf'),
                combined_name('barcha savollar', 'docx'),
                combined_name('titul varaqlari', 'pdf'),
            })
            pages = PdfReader(BytesIO(archive.read(combined_name('barcha savollar', 'pdf')))).pages
            self.assertEqual(len(pages), 8)
            self.assertEqual([pages[i].extract_text().strip() for i in (0, 1, 3, 4, 5, 7)],
                             ['variant_1', '', '', 'variant_2', '', ''])
            self.assertTrue(pages[2].extract_text().strip())
            single = [name for name in archive.namelist() if name.startswith('02_') and name.endswith('.pdf')]
            self.assertEqual(len(single), 2)
            for index, name in enumerate(sorted(single)):
                own = PdfReader(BytesIO(archive.read(name))).pages
                self.assertEqual([page.extract_text() for page in own],
                                 [pages[index * 4].extract_text(), pages[index * 4 + 2].extract_text()])
            sheets = PdfReader(BytesIO(archive.read(combined_name('titul varaqlari', 'pdf')))).pages
            self.assertEqual(len(sheets), 2)
            word = Document(BytesIO(archive.read(combined_name('barcha savollar', 'docx'))))
            self.assertEqual(len(word.element.xpath('.//w:drawing')), 0)
            expected = []
            for variant in test.variants.all().order_by('variant_number'):
                doc = Document(BytesIO(questions_only_docx(original_files[variant.pk])))
                expected.extend(p.text for p in doc.paragraphs if p.text)
            self.assertEqual([p.text for p in word.paragraphs if p.text], expected)
            self.assertIn('04_javob_kalitlari/' + native_test_download_name(test, 'javob kalitlari', 'xlsx'),
                          archive.namelist())
        self.assertEqual([i['key'] for i in captured], ['variant_1', 'variant_2'])
        for variant in test.variants.all():
            self.assertEqual(Path(variant.docx_file.path).read_bytes(), original_files[variant.pk])

    def test_missing_or_invalid_pdf_fails_instead_of_word_fallback(self):
        test = self.make_test(1)
        for mapping in ({}, {'variant_1': b'broken pdf'}):
            with patch.object(builder, 'convert_docx_items_to_pdf_bytes', return_value=(mapping, 'converter unavailable')):
                with self.assertRaisesRegex(ValueError, 'PDFga'):
                    builder.build_enhanced_zip_from_saved_variants(test)
                response = word_native_zip_download_api(self.factory.get('/'), test.pk)
                self.assertEqual(response.status_code, 503)
                self.assertIn('converter unavailable', response.data['detail'])
                from exams.web_views.word_native import build_zip_from_saved_variants
                with self.assertRaises(ValueError):
                    build_zip_from_saved_variants(test)

    def test_missing_variant_never_creates_incomplete_combined_pdf(self):
        test = self.make_test(1)
        test.variants.first().docx_file.delete(save=True)
        with self.assertRaisesRegex(ValueError, 'Word fayli topilmadi'):
            builder.build_enhanced_zip_from_saved_variants(test)

    def test_missing_disk_file_has_clear_error(self):
        test = self.make_test(1)
        Path(test.variants.first().docx_file.path).unlink()
        with self.assertRaisesRegex(ValueError, 'faylini o‘qib'):
            builder.build_enhanced_zip_from_saved_variants(test)

    def test_converter_retries_only_missing_outputs_and_cleans_temp_files(self):
        calls = []
        def primary(paths, out):
            calls.append(list(paths))
            (Path(out) / (Path(paths[0]).stem + '.pdf')).write_bytes(pdf_bytes('first'))
            return False, 'second failed'
        def fallback(paths, out):
            calls.append(list(paths))
            for path in paths:
                (Path(out) / (Path(path).stem + '.pdf')).write_bytes(pdf_bytes('second'))
            return True, ''
        items = [{'key': str(i), 'docx_bytes': b'docx fixture'} for i in range(2)]
        with patch.object(builder.platform, 'system', return_value='Windows'), \
             patch.object(builder, '_convert_docx_paths_with_word_com', side_effect=primary), \
             patch.object(builder, 'convert_with_windows_word', side_effect=fallback), \
             patch.object(builder, '_convert_docx_paths_with_libreoffice', side_effect=AssertionError('not needed')):
            results, diagnostics = builder.convert_docx_items_to_pdf_bytes(items)
        self.assertEqual(set(results), {'0', '1'})
        self.assertEqual([len(call) for call in calls], [2, 1])
        self.assertIn('second failed', diagnostics)
        self.assertTrue(all(not Path(path).exists() for call in calls for path in call))

    def test_empty_and_bad_converter_results_are_reported(self):
        items = [{'key': 'combined_questions', 'docx_bytes': b'docx fixture'}]
        with patch.object(builder.platform, 'system', return_value='Linux'), \
             patch.object(builder, '_convert_docx_paths_with_libreoffice', return_value=(True, '')):
            results, diagnostics = builder.convert_docx_items_to_pdf_bytes(items)
        self.assertEqual(results, {})
        self.assertIn('PDF fayl', diagnostics)
        self.assertFalse(valid_pdf(b'%PDF-not-a-real-file'))

    def test_merges_every_page_in_variant_order(self):
        first = BytesIO()
        pdf = canvas.Canvas(first)
        for label in ('V1 page 1', 'V1 page 2'):
            pdf.drawString(40, 800, label); pdf.showPage()
        pdf.save()
        result = merge_question_pdfs([(1, first.getvalue()), (2, pdf_bytes('V2 page 1'))])
        pages = PdfReader(BytesIO(result)).pages
        self.assertEqual([p.extract_text().strip() for p in pages], ['V1 page 1', 'V1 page 2', 'V2 page 1'])
        with self.assertRaisesRegex(ValueError, '2-variant'):
            merge_question_pdfs([(1, first.getvalue()), (2, b'invalid')])

    def test_no_sheet_reuses_individual_conversion(self):
        test = self.make_test(2)
        captured = []
        def convert(items):
            captured.extend(items)
            return {i['key']: pdf_bytes(i['key']) for i in items}, ''
        with patch.object(builder, 'convert_docx_items_to_pdf_bytes', side_effect=convert):
            output = builder.build_enhanced_zip_from_saved_variants(test)
        self.assertEqual([i['key'] for i in captured], ['variant_1', 'variant_2'])
        with ZipFile(output) as archive:
            name = '03_umumiy_fayllar/' + native_test_download_name(test, 'barcha savollar', 'pdf')
            pages = PdfReader(BytesIO(archive.read(name))).pages
            self.assertEqual(len(pages), 8)
            self.assertEqual([pages[i].extract_text().strip() for i in (0, 1, 3, 4, 5, 7)],
                             ['variant_1', '', '', 'variant_2', '', ''])

    def test_questions_without_title_reuses_rendered_parts(self):
        test = self.make_test(2)
        def convert(items):
            return {item["key"]: pdf_bytes(item["key"]) for item in items}, ""
        with patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=convert) as converter:
            titled = builder.build_combined_questions_pdf_from_saved_variants(test)
            plain = builder.build_combined_questions_pdf_from_saved_variants(test, include_title=False)
            self.assertEqual(converter.call_count, 1)
        pages = PdfReader(BytesIO(plain)).pages
        self.assertEqual([page.extract_text().strip() for page in pages], ["variant_1", "variant_2"])
        self.assertEqual(len(PdfReader(BytesIO(titled)).pages), 8)
        with patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=AssertionError("cache")):
            self.assertEqual(plain, builder.build_combined_questions_pdf_from_saved_variants(test, include_title=False))
            self.assertEqual(titled, builder.build_combined_questions_pdf_from_saved_variants(test))

    def test_zip_cache_reuses_export_and_invalidates_on_answer_change(self):
        test = self.make_test(1)
        with patch.object(builder, "build_enhanced_zip_from_saved_variants",
                          return_value=BytesIO(b"archive")) as export:
            first = builder.prepare_cached_native_zip(test)
            self.assertEqual(Path(first).read_bytes(), b"archive")
            self.assertEqual(first, builder.prepare_cached_native_zip(test))
            self.assertEqual(export.call_count, 1)
            variant = test.variants.first()
            variant.answer_rows = [{"number": 1, "answer": "B"}]
            variant.save(update_fields=["answer_rows"])
            second = builder.prepare_cached_native_zip(test)
            self.assertNotEqual(first, second)
            self.assertEqual(export.call_count, 2)

    def test_answer_sheet_cache_reuses_render(self):
        test = self.make_test(1)
        with patch.object(builder, "build_combined_answer_sheets_pdf",
                          return_value=BytesIO(b"pdf")) as render:
            self.assertEqual(builder.cached_answer_sheets_pdf(test), b"pdf")
            self.assertEqual(builder.cached_answer_sheets_pdf(test), b"pdf")
            self.assertEqual(render.call_count, 1)

    def test_zip_reuses_pdf_and_restored_file_keeps_cache(self):
        test = self.make_test(2)
        def convert(items):
            return {item["key"]: pdf_bytes(item["key"]) for item in items}, ""
        with patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=convert) as converter:
            builder.build_combined_questions_pdf_from_saved_variants(test)
            for variant in test.variants.all():  # Telegramdan qaytarilgan faylning vaqti boshqa bo'ladi
                os.utime(variant.docx_file.path, (1, 1))
            with patch.object(builder, "merge_print_variant_pdfs", side_effect=AssertionError("cache")):
                builder.build_combined_questions_pdf_from_saved_variants(test)
                builder.build_enhanced_zip_from_saved_variants(test)
            self.assertEqual(converter.call_count, 1)

    def test_font_that_fits_nobody_is_tried_on_two_variants_only(self):
        def pages(count):
            out = BytesIO(); pdf = canvas.Canvas(out)
            for _ in range(count):
                pdf.drawString(40, 800, "x"); pdf.showPage()
            pdf.save(); return out.getvalue()
        keys = [(n, f"v{n}", False) for n in range(1, 7)]
        calls = []
        def convert(items):
            calls.append(len(items))
            return {i["key"]: pages(3 if i["docx_bytes"] == 12 else 2) for i in items}, ""
        with patch.object(builder, "compact_question_docx", side_effect=lambda data, font: font), \
                patch.object(builder, "questions_only_docx", side_effect=lambda data: data), \
                patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=convert):
            parts = builder.prepare_print_question_parts(
                keys, {k: pages(3) for _, k, _ in keys}, [{"key": k, "docx_bytes": b""} for _, k, _ in keys])
        self.assertEqual(calls, [2, 2, 4])
        self.assertEqual([len(PdfReader(BytesIO(data)).pages) for _, data in parts], [2] * 6)

    def test_long_test_skips_the_useless_normal_pass(self):
        def pages(count):
            out = BytesIO(); pdf = canvas.Canvas(out)
            for _ in range(count):
                pdf.drawString(40, 800, "x"); pdf.showPage()
            pdf.save(); return out.getvalue()
        for shrink, expected, fits in ((12, [2, 2, 4], True), (None, [2, 2, 2, 6], False)):
            test, calls = self.make_test(1), []
            first = test.variants.first()
            for number in range(3, 7):
                doc = Document(first.docx_file.path); doc.add_paragraph(str(number))
                first.pk, first.variant_number = None, number
                first.docx_file.save(f"v{number}.docx", ContentFile(fixtures.doc_bytes(doc)))
            def convert(items):
                calls.append(len(items))
                return {i["key"]: pages(2 if i["docx_bytes"] == shrink else 3) for i in items}, ""
            with patch.object(builder, "compact_question_docx", side_effect=lambda data, font: font), \
                    patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=convert):
                if fits:
                    self.assertEqual(len(PdfReader(BytesIO(builder.build_combined_questions_pdf_from_saved_variants(test))).pages), 24)
                else:
                    with self.assertRaises(builder.QuestionsTooLong):
                        builder.build_combined_questions_pdf_from_saved_variants(test)
                    plain = builder.build_combined_questions_pdf_from_saved_variants(test, include_title=False)
                    self.assertEqual(len(PdfReader(BytesIO(plain)).pages), 18)
            self.assertEqual(calls, expected)

    def test_changed_variant_reuses_other_rendered_parts(self):
        test = self.make_test(2)
        calls = []
        def convert(items):
            calls.append([item["key"] for item in items])
            return {item["key"]: pdf_bytes(item["key"]) for item in items}, ""
        with patch.object(builder, "convert_docx_items_to_pdf_bytes", side_effect=convert):
            builder.build_combined_questions_pdf_from_saved_variants(test)
            variant = test.variants.get(variant_number=2)
            path = Path(variant.docx_file.path)
            doc = Document(str(path))
            doc.add_paragraph("Yangi savol")
            doc.save(str(path))
            builder.build_combined_questions_pdf_from_saved_variants(test)
        self.assertEqual(calls, [["variant_1", "variant_2"], ["variant_2"]])

    def test_partial_success_does_not_drop_failed_variant(self):
        test = self.make_test(2)
        with patch.object(builder, 'convert_docx_items_to_pdf_bytes', return_value=({'variant_1': pdf_bytes()}, 'failed second')):
            with self.assertRaisesRegex(ValueError, '2-variant'):
                builder.build_enhanced_zip_from_saved_variants(test)

    def test_word_merge_keeps_namespace_declarations_math_and_images(self):
        documents = []
        for number in (1, 2):
            doc = Document()
            doc.add_paragraph(f'Variant {number}')
            math = OxmlElement('m:oMath')
            run = OxmlElement('m:r'); text = OxmlElement('m:t'); text.text = 'x²+1'
            run.append(text); math.append(run)
            doc.add_paragraph()._p.append(math)
            doc.add_paragraph().add_run().add_picture(picture(), width=Cm(3))
            documents.append(fixtures.doc_bytes(doc))
        merged = builder.merge_docx_files_preserving_ooxml(documents).getvalue()
        with ZipFile(BytesIO(merged)) as archive:
            root = etree.fromstring(archive.read('word/document.xml'))
            attr = '{http://schemas.openxmlformats.org/markup-compatibility/2006}Ignorable'
            for node in root.iter():
                for prefix in node.get(attr, '').split():
                    self.assertIn(prefix, node.nsmap)
        document = Document(BytesIO(merged))
        self.assertEqual(len(document.element.xpath('.//m:oMath')), 2)
        self.assertEqual(len(document.inline_shapes), 2)
        ids = document.element.xpath('.//wp:docPr/@id')
        self.assertEqual(len(set(ids)), len(ids))
        for shape in document.inline_shapes:
            self.assertIn(shape._inline.graphic.graphicData.pic.blipFill.blip.embed, document.part.rels)

    def test_title_pdf_renders_only_missing_sheets_with_correct_ids(self):
        test = self.make_test(1)
        variants = list(test.variants.order_by('variant_number'))
        first = Path(variants[0].docx_file.path).read_bytes()
        second = Document(variants[1].docx_file.path)
        second.add_paragraph('Question picture').add_run().add_picture(picture(), width=Cm(4))
        data = {1: self.with_sheet(first), 2: fixtures.doc_bytes(second)}
        output = builder.build_combined_answer_sheets_pdf(test, data)
        self.assertEqual(len(PdfReader(output).pages), 2)
        self.sheet_renderer.assert_called_once()
        job = self.sheet_renderer.call_args.args[0]
        self.assertEqual(job['variant_number'], 2)
        self.assertEqual(job['id_number'], builder.get_variant_id_number(variants[1]))
        self.assertEqual(job['question_count'], test.question_count)
