import random

from exams.models import GeneratedTest, TestVariant, VariantQuestion


def populate_generated_test(generated_test, question_set, variant_count, shuffle_options=True):
    questions = list(question_set.questions.all())

    if not questions:
        raise ValueError("Bu test bank ichida hali savollar yo‘q.")

    question_count = len(questions)

    generated_test.question_set = question_set
    generated_test.title = f"{question_set.title} - random variantlar"
    generated_test.subject = question_set.subject
    generated_test.grade = question_set.grade
    generated_test.question_count = question_count
    generated_test.variant_count = variant_count
    generated_test.shuffle_options = shuffle_options
    generated_test.save()

    generated_test.variants.all().delete()

    selected_questions = questions.copy()

    for variant_number in range(1, variant_count + 1):
        test_variant = TestVariant.objects.create(
            generated_test=generated_test,
            variant_number=variant_number
        )

        variant_questions = selected_questions.copy()
        random.shuffle(variant_questions)

        for order, question in enumerate(variant_questions, start=1):
            options = [
                ('A', question.option_a),
                ('B', question.option_b),
                ('C', question.option_c),
                ('D', question.option_d),
            ]

            original_correct_text = dict(options)[question.correct_answer]

            if shuffle_options:
                random.shuffle(options)

            new_options = {}
            new_correct_answer = None

            for new_letter, old_option in zip(['A', 'B', 'C', 'D'], options):
                old_letter, option_text = old_option
                new_options[new_letter] = option_text

                if option_text == original_correct_text:
                    new_correct_answer = new_letter

            VariantQuestion.objects.create(
                test_variant=test_variant,
                original_question=question,
                order=order,
                text=question.text,
                image=question.image,
                option_a=new_options['A'],
                option_b=new_options['B'],
                option_c=new_options['C'],
                option_d=new_options['D'],
                correct_answer=new_correct_answer
            )

    return generated_test


def create_generated_test_from_question_set(question_set, variant_count, shuffle_options=True):
    generated_test = GeneratedTest.objects.create(
        question_set=question_set,
        title=f"{question_set.title} - random variantlar",
        subject=question_set.subject,
        grade=question_set.grade,
        question_count=question_set.questions.count(),
        variant_count=variant_count,
        shuffle_options=shuffle_options
    )

    return populate_generated_test(
        generated_test=generated_test,
        question_set=question_set,
        variant_count=variant_count,
        shuffle_options=shuffle_options
    )