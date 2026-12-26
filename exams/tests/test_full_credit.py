"""Regression coverage for the teacher's 'no correct option' decision."""
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document
from openpyxl import load_workbook

from exams.tests import test_deferred_answers as fixtures
from exams.services.answer_policy import FULL_CREDIT, FULL_CREDIT_LABEL, FULL_CREDIT_NOTE, answer_is_correct
from exams.services.word_answer_keys import variant_key_ready, original_catalog
from exams.api_views.word_answer_key import word_native_answer_key_api
from exams.web_views.word_native import (
    compare_detected_answers_with_key, build_result_payload, build_original_question_usage_stats,
    build_answer_key_matrix, build_answer_keys_docx, build_answer_keys_excel,
    build_scan_results_docx, save_variants_for_native_test, parse_native_questions_from_docx,
)
from exams.api_views.word_native_online import word_native_online_submit_api, build_question_shell
from exams.models import WordNativeScanSession, WordNativeScanResult
from api.serializers import build_result_summary
from api.views import word_native_check_api, word_native_online_submit_api as legacy_submit


class FullCreditTests(TestCase):
    setUp = fixtures.DeferredAnswerTests.setUp
    make_test = fixtures.DeferredAnswerTests.make_test
    put = fixtures.DeferredAnswerTests.put

    def make_result(self, test, detected):
        variant = test.variants.first()
        session = WordNativeScanSession.objects.create(native_test=test)
        return WordNativeScanResult.objects.create(
            session=session, variant=variant, file_name='scan.jpg', detected_answers=detected,
            **compare_detected_answers_with_key(detected, variant.answer_key),
        )

    def test_scan_every_answer_and_missing_get_exactly_one_point(self):
        for detected in ['A', 'B', 'C', 'D', 'BLANK', 'MULTIPLE', '', None]:
            with self.subTest(detected=detected):
                scores = compare_detected_answers_with_key({'1': detected, '2': 'B'}, {'1': FULL_CREDIT, '2': 'A'})
                self.assertEqual(scores['correct_count'], 1)
                self.assertEqual(scores['wrong_count'], 1)
                self.assertEqual(scores['wrong_questions'], [2])
                self.assertEqual(scores['blank_count'], 0)
                self.assertEqual(scores['multiple_count'], 0)
                self.assertEqual(scores['score_percent'], 50)
        self.assertEqual(compare_detected_answers_with_key({}, {'1': FULL_CREDIT})['score_percent'], 100)

    def test_regular_keys_keep_previous_scoring_and_unknown_key_blocked(self):
        scores = compare_detected_answers_with_key({'1': 'A', '2': 'D', '3': 'BLANK', '4': 'MULTIPLE'},
                                                  {'1': 'A', '2': 'B', '3': 'C', '4': 'D'})
        self.assertEqual((scores['correct_count'], scores['wrong_count'], scores['blank_count'], scores['multiple_count']), (1, 3, 1, 1))
        self.assertFalse(answer_is_correct('ALL', 'A'))
        for key in ('', 'UNKNOWN', None):
            with self.assertRaises(ValueError): compare_detected_answers_with_key({}, {'1': key})

    def test_teacher_saves_full_credit_through_question_and_option_shuffle(self):
        test = self.make_test(3)
        old_files = {v.pk: Path(v.docx_file.path).read_bytes() for v in test.variants.all()}
        response = self.put(test, {'2': 'ALL', '3': 'B', '4': 'D'})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['ready'])
        test.refresh_from_db()
        page = word_native_answer_key_api(self.factory.get('/'), test.pk)
        self.assertEqual(page.data['questions'][0]['answer'], FULL_CREDIT)
        for variant in test.variants.all():
            self.assertTrue(variant_key_ready(variant))
            for row in variant.answer_rows:
                if row['source_id'] == '2': self.assertEqual(row['correct_answer'], FULL_CREDIT)
                else:
                    option = next(o for o in row['options'] if o['label'] == row['correct_answer'])
                    self.assertEqual(option['original_label'], {'3': 'B', '4': 'D'}[row['source_id']])
            self.assertEqual(Path(variant.docx_file.path).read_bytes(), old_files[variant.pk])
        # A genuinely unanswered key still blocks checking.
        test = self.make_test(2)
        self.assertFalse(self.put(test, {'2': 'ALL'}).data['ready'])

    def test_previous_blank_and_multiple_results_recalculate_and_revert(self):
        for detected in ('A', 'B', 'C', 'D', 'BLANK', 'MULTIPLE'):
            with self.subTest(detected=detected):
                test = self.make_test(1)
                self.put(test, {'2': 'A'}); test.refresh_from_db()
                result = self.make_result(test, {'1': detected})
                self.assertEqual(self.put(test, {'2': FULL_CREDIT}).status_code, 200)
                result.refresh_from_db()
                self.assertEqual((result.correct_count, result.wrong_count, result.blank_count, result.multiple_count), (1, 0, 0, 0))
                self.assertEqual(result.detected_answers['1'], detected)
                self.assertEqual(result.score_percent, 100)
                test.refresh_from_db()
                self.assertEqual(self.put(test, {'2': 'B'}).status_code, 200)
                result.refresh_from_db()
                expected = compare_detected_answers_with_key(result.detected_answers, result.variant.answer_key)
                self.assertEqual(result.correct_count, expected['correct_count'])
                self.assertEqual(result.blank_count, expected['blank_count'])
                self.assertEqual(result.multiple_count, expected['multiple_count'])

    def test_online_and_legacy_full_credit_for_blank_and_all_choices(self):
        test = self.make_test(1)
        self.put(test, {'2': FULL_CREDIT})
        variant = test.variants.first()
        self.assertTrue(build_question_shell(variant, 1)['online_ready'])
        for endpoint in (word_native_online_submit_api, legacy_submit):
            for answer in ('A', 'B', 'C', 'D', '', 'MULTIPLE'):
                with self.subTest(endpoint=endpoint.__name__, answer=answer):
                    request = self.factory.post('/', {'answers': {'1': answer}}, format='json')
                    response = endpoint(request, test.pk, variant.pk)
                    self.assertEqual(response.status_code, 200, response.data)
                    self.assertEqual(response.data['summary']['correct_count'], 1)
                    self.assertEqual(response.data['summary']['blank_count'], 0)
                    self.assertEqual(response.data['details'][0]['status'], 'correct')

    def test_scan_api_uses_policy_and_preserves_raw_detection(self):
        test = self.make_test(1)
        self.put(test, {'2': FULL_CREDIT})
        detector_result = {'variant_number': 1, 'detected_answers': {'1': 'MULTIPLE'}}
        upload = SimpleUploadedFile('scan.jpg', b'fixture')
        with patch('api.views.process_answer_sheet_image_bytes', return_value=detector_result):
            response = word_native_check_api(self.factory.post('/', {'scan_file': upload}, format='multipart'), test.pk)
        self.assertEqual(response.status_code, 201, response.data)
        result = WordNativeScanResult.objects.get(session__native_test=test)
        self.assertEqual(result.correct_count, 1)
        self.assertEqual(result.detected_answers, {'1': 'MULTIPLE'})
        self.assertFalse(result.session.upload_file)

    def test_serializer_statistics_and_export_agree(self):
        test = self.make_test(1)
        self.put(test, {'2': FULL_CREDIT})
        result = self.make_result(test, {'1': 'BLANK'})
        details = build_result_summary(result)
        self.assertEqual(details['question_details'][0]['status'], 'correct')
        self.assertEqual(details['question_details'][0]['status_label'], 'Hammaga 1 ball')
        self.assertEqual(details['invalid_count'], 0)
        payload = build_result_payload(result)
        self.assertEqual(payload['correct_questions'], [1])
        self.assertEqual(payload['answer_key_summary'][0]['answer'], FULL_CREDIT_LABEL)
        stats = build_original_question_usage_stats([result])
        self.assertEqual((stats[0]['correct'], stats[0]['wrong'], stats[0]['blank']), (1, 0, 0))
        report = Document(build_scan_results_docx(result.session))
        all_text = '\n'.join(c.text for t in report.tables for r in t.rows for c in r.cells)
        self.assertIn(FULL_CREDIT_LABEL, all_text)

    def test_downloaded_keys_are_marked_and_explained(self):
        rows = [{'variant': 1, 'question_number': 1, 'correct_answer': FULL_CREDIT},
                {'variant': 1, 'question_number': 2, 'correct_answer': 'B'}]
        matrix, count = build_answer_key_matrix(rows)
        self.assertEqual(matrix[0][1][1], FULL_CREDIT)
        book = load_workbook(build_answer_keys_excel('Keys', rows))
        self.assertEqual(book.active['B2'].value, '*')
        self.assertEqual(book.active['C2'].value, 'B')
        self.assertEqual(book.active['A3'].value, FULL_CREDIT_NOTE)
        document = Document(build_answer_keys_docx('Keys', rows))
        self.assertIn('1-*', document.tables[0].cell(1, 1).text)
        self.assertIn(FULL_CREDIT_NOTE, [p.text for p in document.paragraphs])

    def test_regeneration_and_legacy_catalog_preserve_full_credit(self):
        test = self.make_test(1)
        self.put(test, {'2': FULL_CREDIT}); test.refresh_from_db()
        save_variants_for_native_test(test, parse_native_questions_from_docx(test.original_file.path))
        self.assertTrue(all(v.answer_key['1'] == FULL_CREDIT for v in test.variants.all()))
        test.source_questions = {}; test.save()
        self.assertEqual(original_catalog(test)['2']['answer'], FULL_CREDIT)
