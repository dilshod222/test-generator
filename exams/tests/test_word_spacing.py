"""Number delimiters and same-paragraph choices must not lose rich content."""
from io import BytesIO
from unittest import TestCase

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image

from exams.services.word_question_parser import parse_questions, visible_text


def read(document):
    stream = BytesIO()
    document.save(stream)
    stream.seek(0)
    return parse_questions(stream)


class WordSpacingTests(TestCase):
    def test_no_space_after_number_and_inline_choices(self):
        doc = Document()
        doc.add_paragraph('1.Savol matni A)bir B)ikki C)uch D)to‘rt')
        q = read(doc)[0]
        self.assertEqual(q['source_number'], '1')
        self.assertEqual(q['question_cell'].text.strip(), 'Savol matni')
        self.assertEqual([o['cell'].text.strip() for o in q['options']], ['bir', 'ikki', 'uch', 'to‘rt'])

    def test_question_starts_with_digits_without_space(self):
        doc = Document()
        doc.add_paragraph('1.12345123451234512345 sonida 10 ta raqam o‘chirilgan. A)2 B)4 C)6 D)8')
        doc.add_paragraph('29.20%i 5 ga teng sonni toping. A)25 B)15 C)30 D)20')
        questions = read(doc)
        self.assertEqual([q['source_number'] for q in questions], ['1', '29'])
        self.assertTrue(questions[0]['question_cell'].text.startswith('12345123451234512345'))
        self.assertTrue(questions[1]['question_cell'].text.startswith('20%i'))

    def test_soft_line_break_and_mixed_whitespace(self):
        for sep in ('', ' ', '\t', '\u00a0'):
            with self.subTest(separator=repr(sep)):
                doc = Document()
                doc.add_paragraph(f'1.{sep}Q A)1 B)2 C)3 D)4\n2){sep}R A)5 B)6 C)7 D)8')
                questions = read(doc)
                self.assertEqual([q['source_number'] for q in questions], ['1', '2'])
                self.assertEqual(questions[1]['question_cell'].text.strip(), 'R')

    def test_split_runs_and_decimal_option_values(self):
        doc = Document(); p = doc.add_paragraph()
        for text in ['24', '.', 'Toping: 2.5 + 3.5. ', 'A', ')2.5 ', 'B', ')3.5 ', 'C)6.0 ', 'D)7.0']:
            p.add_run(text).bold = True
        q = read(doc)[0]
        self.assertEqual(q['source_number'], '24')
        self.assertEqual(q['question_cell'].text.strip(), 'Toping: 2.5 + 3.5.')
        self.assertEqual([o['cell'].text.strip() for o in q['options']], ['2.5', '3.5', '6.0', '7.0'])
        self.assertTrue(q['question_cell'].paragraphs[0].runs[0].bold)

    def test_formula_immediately_after_number_and_inline_choices(self):
        doc = Document(); p = doc.add_paragraph('30.')
        math = OxmlElement('m:oMath'); run = OxmlElement('m:r'); text = OxmlElement('m:t')
        text.text = 'x²+1'; run.append(text); math.append(run); p._p.append(math)
        p.add_run(' bo‘lsa, hisoblang. A)2 B)3 C)4 D)5')
        q = read(doc)[0]
        self.assertEqual(q['source_number'], '30')
        self.assertEqual(len(q['question_cell']._tc.xpath('.//m:oMath')), 1)
        self.assertEqual(q['options'][0]['cell'].text.strip(), '2')

    def test_image_in_same_paragraph_survives(self):
        doc = Document(); p = doc.add_paragraph('1.')
        image = BytesIO(); Image.new('RGB', (8, 8), 'blue').save(image, format='PNG'); image.seek(0)
        p.add_run().add_picture(image)
        p.add_run(' rasmni tanlang. A)bir B)ikki C)uch D)to‘rt')
        q = read(doc)[0]
        blips = q['question_cell']._tc.xpath('.//a:blip')
        self.assertEqual(len(blips), 1)
        self.assertIn(blips[0].get(qn('r:embed')), q['question_cell'].part.related_parts)

    def test_new_question_without_previous_choices_still_rejected(self):
        doc = Document()
        doc.add_paragraph('1.Birinchi savolda variantlar yo‘q')
        doc.add_paragraph('2.12345 soni haqida savol A)1 B)2 C)3 D)4')
        with self.assertRaisesRegex(ValueError, '1-savolda'):
            read(doc)

    def test_no_space_with_choices_on_separate_lines(self):
        doc = Document(); doc.add_paragraph('1.Savol')
        for line in ('A)bir', 'B)ikki', 'C)uch', 'D)to‘rt'):
            doc.add_paragraph(line)
        q = read(doc)[0]
        self.assertEqual(q['question_cell'].text, 'Savol')
        self.assertEqual([o['cell'].text for o in q['options']], ['bir', 'ikki', 'uch', 'to‘rt'])
