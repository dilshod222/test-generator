from io import BytesIO
from unittest import TestCase
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from exams.services.word_question_parser import parse_questions


def parse(document):
    stream = BytesIO(); document.save(stream); stream.seek(0)
    return parse_questions(stream)


def numbered_list(document, fmt, template, number_id):
    root = document.part.numbering_part.element
    abstract = OxmlElement('w:abstractNum'); abstract.set(qn('w:abstractNumId'), str(number_id))
    level = OxmlElement('w:lvl'); level.set(qn('w:ilvl'), '0')
    for name, value in [('start', '1'), ('numFmt', fmt), ('lvlText', template)]:
        item = OxmlElement('w:' + name); item.set(qn('w:val'), value); level.append(item)
    abstract.append(level); root.append(abstract)
    num = OxmlElement('w:num'); num.set(qn('w:numId'), str(number_id))
    aid = OxmlElement('w:abstractNumId'); aid.set(qn('w:val'), str(number_id))
    num.append(aid); root.append(num)


def numbered_paragraph(document, text, number_id):
    paragraph = document.add_paragraph(text)
    paragraph._p.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = number_id


class InnerListTests(TestCase):
    def test_numbered_statements_in_question_eleven(self):
        doc = Document()
        for text in ['11.Quyidagi tasdiqlar to‘g‘rimi?', '1) Birinchi tasdiq.',
                     '2) Ikkinchi tasdiq.', '3) Uchinchi tasdiq.',
                     'A)2;3 B)1;2 C)1;2;3 D)1;3', '12.Keyingi savol A)1 B)2 C)3 D)4']:
            doc.add_paragraph(text)
        questions = parse(doc)
        self.assertEqual([q['source_number'] for q in questions], ['11', '12'])
        stem = questions[0]['question_cell'].text
        for line in ['1) Birinchi tasdiq.', '2) Ikkinchi tasdiq.', '3) Uchinchi tasdiq.']:
            self.assertIn(line, stem)
        self.assertEqual([o['cell'].text.strip() for o in questions[0]['options']], ['2;3', '1;2', '1;2;3', '1;3'])

    def test_lowercase_statements_never_count_as_choices(self):
        doc = Document()
        doc.add_paragraph('1.Fikrlar:\na) bir\nb) ikki\nc) uch\nd) to‘rt\nA)a;b B)b;c C)a;c D)b;d')
        q = parse(doc)[0]
        self.assertIn('a) bir', q['question_cell'].text)
        self.assertIn('d) to‘rt', q['question_cell'].text)
        self.assertEqual(q['options'][0]['cell'].text.strip(), 'a;b')

    def test_same_paragraph_mixed_inner_lists(self):
        doc = Document()
        doc.add_paragraph('1.Fikrlar: 1) bir; 2) ikki; a) uch; b) to‘rt. A)1 B)2 C)3 D)4')
        q = parse(doc)[0]
        self.assertEqual(q['question_cell'].text.strip(), 'Fikrlar: 1) bir; 2) ikki; a) uch; b) to‘rt.')

    def test_parenthesis_top_level_questions_still_work(self):
        doc = Document()
        doc.add_paragraph('1)Savol\n1) ichki fikr\n2) yana fikr\nA)1 B)2 C)3 D)4')
        doc.add_paragraph('2)Keyingi savol A)5 B)6 C)7 D)8')
        self.assertEqual([q['source_number'] for q in parse(doc)], ['1', '2'])

    def test_real_missing_options_still_raise(self):
        doc = Document()
        doc.add_paragraph('11.Fikrlar\n1) Bir\n2) Ikki\na) Uch')
        doc.add_paragraph('12.Yangi savol A)1 B)2 C)3 D)4')
        with self.assertRaisesRegex(ValueError, '11-savolda'):
            parse(doc)

    def test_lowercase_answers_do_not_satisfy_required_uppercase_options(self):
        doc = Document(); doc.add_paragraph('1.Savol a)bir b)ikki c)uch d)to‘rt')
        with self.assertRaisesRegex(ValueError, '1-savolda'):
            parse(doc)

    def test_automatic_lowercase_and_numbered_stems_keep_markers(self):
        doc = Document(); doc.add_paragraph('11.Tasdiqlar:')
        numbered_list(doc, 'decimal', '%1)', 100)
        numbered_list(doc, 'lowerLetter', '%1)', 101)
        numbered_paragraph(doc, 'Birinchi', 100)
        numbered_paragraph(doc, 'Ikkinchi', 100)
        numbered_paragraph(doc, 'Alfa', 101)
        numbered_paragraph(doc, 'Beta', 101)
        doc.add_paragraph('A)bir B)ikki C)uch D)to‘rt')
        q = parse(doc)[0]
        for text in ['1) Birinchi', '2) Ikkinchi', 'a) Alfa', 'b) Beta']:
            self.assertIn(text, q['question_cell'].text)
        self.assertFalse(q['question_cell']._tc.xpath('.//w:numPr'))

    def test_formula_and_formatting_inside_numbered_statement(self):
        doc = Document(); doc.add_paragraph('11.Fikrlar')
        p = doc.add_paragraph(); p.add_run('1) Yuza: ').bold = True
        math = OxmlElement('m:oMath'); run = OxmlElement('m:r'); text = OxmlElement('m:t')
        text.text = 'S=ab'; run.append(text); math.append(run); p._p.append(math)
        doc.add_paragraph('2) Boshqa fikr\nA)1 B)2 C)ikkalasi D)hech biri')
        q = parse(doc)[0]
        self.assertEqual(len(q['question_cell']._tc.xpath('.//m:oMath')), 1)
        self.assertTrue(q['question_cell'].paragraphs[1].runs[0].bold)

    def test_date_footer_is_not_question_or_answer_text(self):
        for date in ['27.04.2016yil', '27.04.2016', '27.04.2016 yil']:
            with self.subTest(date=date):
                doc = Document(); doc.add_paragraph('1.Savol A)1 B)2 C)3 D)4'); doc.add_paragraph(date)
                q = parse(doc)
                self.assertEqual(len(q), 1)
                self.assertEqual(q[0]['options'][3]['cell'].text, '4')

    def test_date_within_stem_is_preserved(self):
        doc = Document(); doc.add_paragraph('1.Sanani tekshiring:')
        doc.add_paragraph('27.04.2016yil'); doc.add_paragraph('A)1 B)2 C)3 D)4')
        self.assertIn('27.04.2016yil', parse(doc)[0]['question_cell'].text)
