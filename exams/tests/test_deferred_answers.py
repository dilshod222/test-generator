from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import random

from django.test import TestCase, override_settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIRequestFactory
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

from exams.models import WordNativeTest, WordNativeVariant, WordNativeScanSession, WordNativeScanResult
from exams.services.word_question_parser import parse_questions
from exams.services.word_answer_keys import prepare_questions, original_catalog, remap_rows, variant_key_ready
from exams.api_views.word_answer_key import word_native_answer_key_api
from exams.web_views.word_native import build_variant_docx, compare_detected_answers_with_key, save_variants_for_native_test
from exams.api_views.word_native_generation import word_native_import_test_bank_api, word_native_import_question_bases_api
from exams.api_views.word_native_online import word_native_online_submit_api
from api.views import word_native_check_api


def doc_bytes(document):
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def plain_doc(count=3):
    document = Document()
    for number in range(1, count + 1):
        document.add_paragraph(f"{number}. Savol {number} matni")
        document.add_paragraph("A) Bir B) Ikki C) Uch D) To'rt")
    return document


class DeferredAnswerTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.temp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)
        self.factory = APIRequestFactory()

    def make_test(self, count=3):
        test = WordNativeTest.objects.create(title="Test", variant_count=2, include_answer_sheet=False)
        test.original_file.save('original.docx', ContentFile(doc_bytes(plain_doc(count))))
        questions = parse_questions(test.original_file.path)
        prepare_questions(test, questions)
        for number in (1, 2):
            stream, rows = build_variant_docx('Test', number, questions, True, True, False)
            variant = WordNativeVariant.objects.create(native_test=test, variant_number=number,
                answer_rows=rows, answer_key={str(r['question_number']): r['correct_answer'] for r in rows})
            variant.docx_file.save(f'variant{number}.docx', ContentFile(stream.getvalue()))
        test.question_count = count
        test.save()
        return test

    def put(self, test, answers, revision=None):
        request = self.factory.put('/', {'answers': answers, 'revision': revision or test.updated_at.isoformat()}, format='json')
        return word_native_answer_key_api(request, test.pk)

    def test_plain_split_runs_multiline_and_columns(self):
        d = Document()
        d.sections[0]._sectPr.find(qn('w:cols')).set(qn('w:num'), '2')
        p = d.add_paragraph()
        for text in ['1', '.', ' Savol ', 'A', ') alpha ', 'B) beta']:
            p.add_run(text).bold = True
        d.add_paragraph('davomi')
        d.add_paragraph('C) gamma\nD) delta')
        d.add_paragraph('8. Boshqa savol\nA) 1 B) 2 C) 3 D) 4')
        questions = parse_questions(BytesIO(doc_bytes(d)))
        self.assertEqual([q['source_number'] for q in questions], ['1', '8'])
        self.assertIn('davomi', questions[0]['options'][1]['cell'].text)
        self.assertTrue(questions[0]['question_cell'].paragraphs[0].runs[0].bold)

    def test_table_optional_keys_and_nonsequential_numbers(self):
        for columns in (6, 7):
            d = Document(); t = d.add_table(rows=3, cols=columns)
            headers = ['Savol', 'A', 'B', 'C', 'D', 'Javob']
            if columns == 7: headers.insert(0, '№')
            for c, text in zip(t.rows[0].cells, headers): c.text = text
            for i in (1, 2):
                values = ['Savol', 'one', 'two', 'three', 'four', 'C' if i == 1 else '']
                if columns == 7: values.insert(0, str(i * 10))
                for c, text in zip(t.rows[i].cells, values): c.text = text
            q = parse_questions(BytesIO(doc_bytes(d)))
            self.assertEqual([x['correct_original_label'] for x in q], ['C', ''])
            self.assertEqual(q[0]['source_number'], '10' if columns == 7 else '1')

    def test_equations_and_images_survive_real_generation(self):
        d = Document(); p = d.add_paragraph('1. Hisoblang ')
        math = OxmlElement('m:oMath'); run = OxmlElement('m:r'); text = OxmlElement('m:t')
        text.text = 'x² + 1'; run.append(text); math.append(run); p._p.append(math)
        picture = BytesIO(); Image.new('RGB', (20, 20), 'blue').save(picture, format='PNG'); picture.seek(0)
        p.add_run().add_picture(picture)
        d.add_paragraph('A) 1 B) 2 C) 3 D) 4')
        q = parse_questions(BytesIO(doc_bytes(d)))
        stream, rows = build_variant_docx('Images', 1, q, False, False, False)
        out = Document(stream)
        self.assertTrue(out.element.xpath('.//m:oMath'))
        self.assertTrue(out.element.xpath('.//w:drawing'))
        self.assertEqual(len(rows[0]['question_content']['images']), 1)
        for blip in out.element.xpath('.//a:blip'):
            self.assertIn(blip.get(qn('r:embed')), out.part.related_parts)

    def test_malformed_rejected(self):
        for text in ['1. Q A) one C) three D) four', '1. Q A) one B) two C) three',
                     '1. Q A) B) two C) three D) four', '1. Q A) one B) two C) three D) four\n1. Other A) a B) b C) c D) d']:
            with self.subTest(text=text):
                d = Document(); d.add_paragraph(text)
                with self.assertRaises(ValueError): parse_questions(BytesIO(doc_bytes(d)))

    def test_word_automatic_numbering(self):
        d = Document()
        for i in range(2):
            d.add_paragraph('Avtomatik savol', style='List Number')
            d.add_paragraph('A) bir B) ikki C) uch D) tort')
        questions = parse_questions(BytesIO(doc_bytes(d)))
        self.assertEqual([q['source_number'] for q in questions], ['1', '2'])

    def test_automatic_letter_choices(self):
        d = Document()
        d.add_paragraph('1. Savol')
        numbering = d.part.numbering_part.element
        abstract = OxmlElement('w:abstractNum'); abstract.set(qn('w:abstractNumId'), '100')
        level = OxmlElement('w:lvl'); level.set(qn('w:ilvl'), '0')
        for name, value in [('start', '1'), ('numFmt', 'upperLetter'), ('lvlText', '%1)')]:
            element = OxmlElement('w:' + name); element.set(qn('w:val'), value); level.append(element)
        abstract.append(level); numbering.append(abstract)
        num = OxmlElement('w:num'); num.set(qn('w:numId'), '100')
        aid = OxmlElement('w:abstractNumId'); aid.set(qn('w:val'), '100'); num.append(aid); numbering.append(num)
        for text in ['bir', 'ikki', 'uch', 'tort']:
            p = d.add_paragraph(text)
            props = p._p.get_or_add_pPr().get_or_add_numPr()
            props.get_or_add_numId().val = 100
        questions = parse_questions(BytesIO(doc_bytes(d)))
        self.assertEqual([o['cell'].text for o in questions[0]['options']], ['bir', 'ikki', 'uch', 'tort'])

    def test_math_only_table_question(self):
        d = Document(); t = d.add_table(rows=2, cols=6)
        for c, text in zip(t.rows[0].cells, ['Q', 'A', 'B', 'C', 'D', 'Key']): c.text = text
        math = OxmlElement('m:oMath'); run = OxmlElement('m:r'); text = OxmlElement('m:t'); text.text = '2+2'
        run.append(text); math.append(run); t.rows[1].cells[0].paragraphs[0]._p.append(math)
        for c, text in zip(t.rows[1].cells[1:], ['1', '2', '3', '4', 'D']): c.text = text
        self.assertEqual(parse_questions(BytesIO(doc_bytes(d)))[0]['correct_original_label'], 'D')

    def test_legacy_rows_can_receive_keys(self):
        test = self.make_test(1)
        for v in test.variants.all():
            for row in v.answer_rows:
                for field in ('source_id', 'source_number', 'source_file'): row.pop(field)
            v.save(update_fields=['answer_rows'])
        test.source_questions = {}; test.save()
        self.assertEqual(self.put(test, {'2': 'C'}).status_code, 200)

    def test_option_permutation_required_and_transaction_rolls_back(self):
        test = self.make_test(1)
        variant = test.variants.last()
        variant.answer_rows[0]['options'] = []
        variant.save(update_fields=['answer_rows'])
        self.assertEqual(self.put(test, {'2': 'A'}).status_code, 400)
        self.assertEqual(test.variants.first().answer_key['1'], '')

    def test_delayed_keys_preserve_files_and_permutations(self):
        random.seed(42)
        test = self.make_test()
        originals = {v.pk: Path(v.docx_file.path).read_bytes() for v in test.variants.all()}
        answers = {'2': 'A', '3': 'B', '4': 'D'}
        response = self.put(test, answers)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['ready'])
        for variant in test.variants.all():
            self.assertTrue(variant_key_ready(variant))
            self.assertEqual(Path(variant.docx_file.path).read_bytes(), originals[variant.pk])
            for row in variant.answer_rows:
                selected = next(o for o in row['options'] if o['label'] == row['correct_answer'])
                self.assertEqual(selected['original_label'], answers[row['source_id']])
        test.refresh_from_db()
        self.assertEqual(original_catalog(test)['2']['answer'], 'A')

    def test_partial_save_and_grading_blocked(self):
        test = self.make_test()
        response = self.put(test, {'2': 'B'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data['ready'])
        variant = test.variants.first()
        with self.assertRaises(ValueError): compare_detected_answers_with_key({}, variant.answer_key)
        scan = word_native_check_api(self.factory.post('/', {}), test.pk)
        self.assertEqual(scan.status_code, 400)
        self.assertFalse(WordNativeScanSession.objects.exists())
        online = word_native_online_submit_api(self.factory.post('/', {'answers': {}}, format='json'), test.pk, variant.pk)
        self.assertEqual(online.status_code, 400)

    def test_stale_and_invalid_put_do_not_change_keys(self):
        test = self.make_test()
        self.assertEqual(self.put(test, {'2': 'Z'}).status_code, 400)
        self.assertEqual(self.put(test, {'invalid': 'A'}).status_code, 400)
        self.assertEqual(self.put(test, {'2': 'A'}, 'old').status_code, 409)
        self.assertFalse(variant_key_ready(test.variants.first()))

    def test_existing_results_recalculated_and_clear_rejected(self):
        test = self.make_test(1)
        self.assertEqual(self.put(test, {'2': 'A'}).status_code, 200)
        test.refresh_from_db(); variant = test.variants.first()
        detected = {'1': variant.answer_key['1']}
        session = WordNativeScanSession.objects.create(native_test=test)
        result = WordNativeScanResult.objects.create(session=session, variant=variant,
            file_name='scan.jpg', detected_answers=detected, **compare_detected_answers_with_key(detected, variant.answer_key))
        response = self.put(test, {'2': 'B'})
        self.assertEqual(response.status_code, 200, response.data)
        result.refresh_from_db(); self.assertEqual(result.correct_count, 0)
        test.refresh_from_db()
        self.assertEqual(self.put(test, {'2': ''}).status_code, 400)
        test.refresh_from_db(); self.assertEqual(test.source_questions['2']['answer'], 'B')

    def test_regeneration_uses_later_keys(self):
        test = self.make_test(1)
        self.put(test, {'2': 'D'}); test.refresh_from_db()
        save_variants_for_native_test(test, parse_questions(test.original_file.path))
        for v in test.variants.all():
            row = v.answer_rows[0]
            self.assertEqual(next(o['original_label'] for o in row['options'] if o['label'] == row['correct_answer']), 'D')

    def test_import_api_accepts_keyless_and_keeps_unsampled_catalog(self):
        upload = SimpleUploadedFile('plain.docx', doc_bytes(plain_doc(5)))
        request = self.factory.post('/', {'title': 'Plain', 'variant_count': '2', 'word_file': upload,
            'use_custom_question_count': 'true', 'question_count': '2', 'include_answer_sheet': 'false'}, format='multipart')
        response = word_native_import_test_bank_api(request)
        self.assertEqual(response.status_code, 201, response.data)
        test = WordNativeTest.objects.get(pk=response.data['id'])
        self.assertEqual(len(test.source_questions), 5)
        self.assertEqual(test.question_count, 2)
        self.assertFalse(response.data['answers_ready'])

    def test_multiple_bases_have_distinct_source_ids(self):
        files = [SimpleUploadedFile(f'base{i}.docx', doc_bytes(plain_doc(2))) for i in (1, 2)]
        request = self.factory.post('/', {'title': 'Bases', 'variant_count': '2', 'base_files': files,
            'include_answer_sheet': 'false'}, format='multipart')
        response = word_native_import_question_bases_api(request)
        self.assertEqual(response.status_code, 201, response.data)
        test = WordNativeTest.objects.get(pk=response.data['id'])
        self.assertEqual(set(test.source_questions), {'1:2', '1:3', '2:2', '2:3'})
        self.assertEqual(self.put(test, {k: 'C' for k in test.source_questions}).status_code, 200)
