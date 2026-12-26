
from django import forms

from exams.models import QuestionSet, Question, GeneratedTest


class QuestionSetForm(forms.ModelForm):
    class Meta:
        model = QuestionSet
        fields = [
            "title",
            "subject",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Masalan: 2-matem test"
            }),
            "subject": forms.Select(attrs={
                "class": "form-select"
            }),
        }

        labels = {
            "title": "Test bank nomi",
            "subject": "Fan",
        }


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = [
            "text",
            "option_a",
            "option_b",
            "option_c",
            "option_d",
            "correct_answer",
        ]

        widgets = {
            "text": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
            }),
            "option_a": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "option_b": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "option_c": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "option_d": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
            }),
            "correct_answer": forms.Select(attrs={
                "class": "form-select",
            }),
        }

        labels = {
            "text": "Savol matni",
            "option_a": "A variant",
            "option_b": "B variant",
            "option_c": "C variant",
            "option_d": "D variant",
            "correct_answer": "To‘g‘ri javob",
        }


class GenerateFromQuestionSetForm(forms.Form):
    variant_count = forms.IntegerField(
        label="Variantlar soni",
        min_value=1,
        max_value=100,
        initial=5,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 5"
        })
    )

    shuffle_options = forms.BooleanField(
        label="Javob variantlarini ham random qilish",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input"
        })
    )


class GeneratedTestEditForm(forms.ModelForm):
    variant_count = forms.IntegerField(
        label="Variantlar soni",
        min_value=1,
        max_value=100,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
        })
    )

    shuffle_options = forms.BooleanField(
        label="Javob variantlarini ham random qilish",
        required=False,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input"
        })
    )

    class Meta:
        model = GeneratedTest
        fields = [
            "title",
            "variant_count",
            "shuffle_options",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
            }),
        }

        labels = {
            "title": "Test nomi",
        }


class WordImportForm(forms.Form):
    title = forms.CharField(
        label="Test bank nomi",
        max_length=255,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 2-matem test"
        })
    )

    subject = forms.ChoiceField(
        label="Fan",
        choices=QuestionSet.SUBJECT_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select"
        })
    )

    word_file = forms.FileField(
        label="Word fayl",
        help_text=".docx formatdagi test jadvalini yuklang",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": ".docx"
        })
    )

    class AnswerSheetGeneratorForm(forms.Form):
        variant_number = forms.IntegerField(
            label="Variant raqami",
            required=False,
            min_value=1,
            max_value=999,
            widget=forms.NumberInput(attrs={
                "class": "form-control",
                "placeholder": "Masalan: 4 yoki bo‘sh qoldiring",
            }),
            help_text=(
                "Ixtiyoriy. Agar kiritilsa, masalan 4 → 004 avtomatik bo‘yaladi. "
                "Agar bo‘sh qoldirilsa, variant raqami bo‘yalmaydi va o‘quvchi qo‘lda belgilaydi."
            )
        )

        question_count = forms.IntegerField(
            label="Savollar soni",
            min_value=1,
            max_value=90,
            initial=90,
            widget=forms.NumberInput(attrs={
                "class": "form-control",
                "placeholder": "Masalan: 30, 60 yoki 90",
            }),
            help_text="1–30 bitta ustun, 31–60 ikkita, 61–90 uchta ustun bo‘lib chiqadi."
        )


class AnswerSheetGeneratorForm(forms.Form):
    variant_number = forms.IntegerField(
        label="Variant raqami",
        required=False,
        min_value=1,
        max_value=999,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 4 yoki bo‘sh qoldiring",
        }),
        help_text=(
            "Ixtiyoriy. Agar kiritilsa, masalan 4 → 004 avtomatik bo‘yaladi. "
            "Agar bo‘sh qoldirilsa, variant raqami bo‘yalmaydi va o‘quvchi qo‘lda belgilaydi."
        )
    )

    question_count = forms.IntegerField(
        label="Savollar soni",
        min_value=1,
        max_value=90,
        initial=90,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 30, 60 yoki 90",
        }),
        help_text="1–30 bitta ustun, 31–60 ikkita, 61–90 uchta ustun bo‘lib chiqadi."
    )