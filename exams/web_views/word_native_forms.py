from django import forms

from exams.models import WordNativeTest


class WordNativeImportForm(forms.Form):
    title = forms.CharField(
        label="Test nomi",
        max_length=255,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 2-matem test",
        })
    )

    subject = forms.ChoiceField(
        label="Fan",
        choices=WordNativeTest.SUBJECT_CHOICES,
        widget=forms.Select(attrs={
            "class": "form-select",
        })
    )

    variant_count = forms.IntegerField(
        label="Variantlar soni",
        min_value=1,
        max_value=100,
        initial=5,
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "placeholder": "Masalan: 5",
        })
    )

    shuffle_questions = forms.BooleanField(
        label="Savollar tartibini random qilish",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        })
    )

    shuffle_options = forms.BooleanField(
        label="Javob variantlarini ham random qilish",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        })
    )

    include_answer_sheet = forms.BooleanField(
        label="Har bir Word variant oxiriga javoblar varaqasini qo‘shish",
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        })
    )

    word_file = forms.FileField(
        label="Word fayl",
        help_text=".doc yoki .docx formatdagi jadvalni yuklang",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": ".doc,.docx",
        })
    )


class WordNativeTestEditForm(forms.ModelForm):
    class Meta:
        model = WordNativeTest

        fields = [
            "title",
            "subject",
            "variant_count",
            "shuffle_questions",
            "shuffle_options",
            "include_answer_sheet",
        ]

        widgets = {
            "title": forms.TextInput(attrs={
                "class": "form-control",
            }),
            "subject": forms.Select(attrs={
                "class": "form-select",
            }),
            "variant_count": forms.NumberInput(attrs={
                "class": "form-control",
                "min": 1,
                "max": 100,
            }),
            "shuffle_questions": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "shuffle_options": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
            "include_answer_sheet": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }

        labels = {
            "title": "Test nomi",
            "subject": "Fan",
            "variant_count": "Variantlar soni",
            "shuffle_questions": "Savollar tartibini random qilish",
            "shuffle_options": "Javob variantlarini ham random qilish",
            "include_answer_sheet": "Har bir Word variant oxiriga javoblar varaqasini qo‘shish",
        }

class WordNativeScanUploadForm(forms.Form):
    scan_file = forms.FileField(
        label="Skan qilingan javoblar varaqasi",
        help_text="Bitta rasm (.jpg, .png) yoki ZIP ichida ko‘p rasm yuklang.",
        widget=forms.ClearableFileInput(attrs={
            "class": "form-control",
            "accept": ".zip,.jpg,.jpeg,.png,.webp",
        })
    )

    fill_threshold = forms.FloatField(
        label="Bo‘yalgan bubble sezgirligi",
        min_value=0.10,
        max_value=0.80,
        initial=0.28,
        help_text="Default 0.28. Agar bo‘yalgan javoblarni ko‘rmasa, 0.22 qilib ko‘ring. Agar noto‘g‘ri ko‘p ushlasa, 0.35 qiling.",
        widget=forms.NumberInput(attrs={
            "class": "form-control",
            "step": "0.01",
        })
    )