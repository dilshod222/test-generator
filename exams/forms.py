from django import forms
from .models import Question, QuestionSet, GeneratedTest


class QuestionSetForm(forms.ModelForm):
    class Meta:
        model = QuestionSet
        fields = ['title', 'subject']

        labels = {
            'title': 'Test nomi',
            'subject': 'Fan',
        }


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = [
            'text',
            'image',
            'option_a',
            'option_b',
            'option_c',
            'option_d',
            'correct_answer',
        ]

        labels = {
            'text': 'Savol matni',
            'image': 'Savol rasmi',
            'option_a': 'A variant',
            'option_b': 'B variant',
            'option_c': 'C variant',
            'option_d': 'D variant',
            'correct_answer': 'To‘g‘ri javob',
        }

        widgets = {
            'text': forms.Textarea(attrs={'rows': 5}),
            'option_a': forms.Textarea(attrs={'rows': 3}),
            'option_b': forms.Textarea(attrs={'rows': 3}),
            'option_c': forms.Textarea(attrs={'rows': 3}),
            'option_d': forms.Textarea(attrs={'rows': 3}),
        }


class GenerateFromQuestionSetForm(forms.Form):
    variant_count = forms.IntegerField(
        label="Variantlar soni",
        min_value=1,
        max_value=50
    )

    shuffle_options = forms.BooleanField(
        label="Javob variantlarini ham aralashtirish",
        required=False,
        initial=True
    )


class GeneratedTestEditForm(forms.ModelForm):
    class Meta:
        model = GeneratedTest
        fields = ['variant_count', 'shuffle_options']

        labels = {
            'variant_count': 'Variantlar soni',
            'shuffle_options': 'Javob variantlarini ham aralashtirish',
        }