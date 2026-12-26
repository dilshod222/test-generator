import os
import unittest
from io import BytesIO
from pathlib import Path
from collections import Counter

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

from exams.services.word_question_parser import parse_questions, expand_math_option_markers


def run(text):
    element = OxmlElement('m:r')
    node = OxmlElement('m:t'); node.text = text
    element.append(node)
    return element


def fraction(numerator='17', denominator='6'):
    element = OxmlElement('m:f')
    for name, text in [('m:num', numerator), ('m:den', denominator)]:
        child = OxmlElement(name); child.append(run(text)); element.append(child)
    return element


def parse(document):
    data = BytesIO(); document.save(data); data.seek(0)
    return parse_questions(data)


def math_text(cell):
    return ''.join(n.text or '' for n in cell._tc.iter(qn('m:t'))).strip()


class MathOptionTests(unittest.TestCase):
    def test_labels_split_across_runs_keep_fractions(self):
        document = Document(); document.add_paragraph('1.Savol')
        for label in 'ABCD':
            math = OxmlElement('m:oMath')
            math.extend([run(label), run(') arctg'), fraction()])
            document.add_paragraph()._p.append(math)
        question = parse(document)[0]
        for option in question['options']:
            self.assertEqual(math_text(option['cell']), 'arctg176')
            self.assertEqual(len(list(option['cell']._tc.iter(qn('m:f')))), 1)

    def test_all_options_in_one_math_object(self):
        document = Document(); document.add_paragraph('1. Hisoblang')
        math = OxmlElement('m:oMath')
        for label, number in zip('ABCD', ('2', '3', '4', '5')):
            math.extend([run(f' {label}) '), fraction(number, '7')])
        document.add_paragraph()._p.append(math)
        self.assertEqual([math_text(o['cell']) for o in parse(document)[0]['options']], ['27', '37', '47', '57'])

    def test_display_math_options_and_plain_options_mix(self):
        document = Document(); document.add_paragraph('1. Savol A) oddiy')
        display = OxmlElement('m:oMathPara'); display.append(OxmlElement('m:oMathParaPr'))
        math = OxmlElement('m:oMath'); math.append(run('B) 2 C) 3')); display.append(math)
        document.add_paragraph()._p.append(display)
        document.add_paragraph('D) yakun')
        question = parse(document)[0]
        self.assertEqual(question['options'][0]['cell'].text, 'oddiy')
        self.assertEqual(math_text(question['options'][1]['cell']), '2')
        self.assertEqual(math_text(question['options'][2]['cell']), '3')
        self.assertEqual(len(list(question['options'][1]['cell']._tc.iter(qn('m:oMathPara')))), 1)

    def test_math_function_and_nested_labels_are_not_delimiters(self):
        document = Document(); paragraph = document.add_paragraph('1. Hisoblang ')
        math = OxmlElement('m:oMath'); math.extend([run('f(A) + '), fraction('A)', 'B)')])
        paragraph._p.append(math)
        before = paragraph._p.xml
        self.assertEqual(expand_math_option_markers(paragraph)._p.xml, before)
        document.add_paragraph('A) 1 B) 2 C) 3 D) 4')
        self.assertEqual(len(parse(document)), 1)

    def test_formula_starting_with_number_is_not_a_question(self):
        document = Document(); document.add_paragraph('1. Savol')
        math = OxmlElement('m:oMath'); math.append(run('1.25+x'))
        document.add_paragraph()._p.append(math)
        document.add_paragraph('A) 1 B) 2 C) 3 D) 4')
        self.assertEqual(len(parse(document)), 1)

    def test_invalid_order_and_empty_choices_still_rejected(self):
        for content in ('A) 1 C) 2 B) 3 D) 4', 'A) B) 2 C) 3 D) 4'):
            with self.subTest(content=content):
                document = Document(); document.add_paragraph('1. Savol')
                math = OxmlElement('m:oMath'); math.append(run(content))
                document.add_paragraph()._p.append(math)
                with self.assertRaises(ValueError): parse(document)

    def test_original_xml_is_not_modified(self):
        document = Document(); paragraph = document.add_paragraph()
        math = OxmlElement('m:oMath'); math.extend([run('A) '), fraction()]); paragraph._p.append(math)
        original = paragraph._p.xml
        expanded = expand_math_option_markers(paragraph)
        self.assertEqual(paragraph._p.xml, original)
        self.assertIn('A)', expanded.text)

    @unittest.skipUnless(os.environ.get('MATH_OPTIONS_DOCX'), 'Set MATH_OPTIONS_DOCX to test the real document')
    def test_real_document_all_45_and_complex_math_preserved(self):
        path = Path(os.environ['MATH_OPTIONS_DOCX']); original = path.read_bytes()
        source = Document(BytesIO(original))
        questions = parse_questions(BytesIO(original))
        self.assertEqual([q['source_number'] for q in questions], [str(n) for n in range(1, 46)])
        for number in (37, 38, 42):
            self.assertEqual([o['original_label'] for o in questions[number-1]['options']], list('ABCD'))
        for tag in ('m:f', 'm:sSup', 'm:sSub', 'm:rad', 'm:d', 'm:eqArr'):
            before = Counter(etree.tostring(n, method='c14n') for n in source.element.iter(qn(tag)))
            after = Counter()
            for question in questions:
                for cell in [question['question_cell']] + [o['cell'] for o in question['options']]:
                    after.update(etree.tostring(n, method='c14n') for n in cell._tc.iter(qn(tag)))
            self.assertEqual(before, after, tag)
        self.assertEqual(path.read_bytes(), original)
