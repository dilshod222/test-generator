from django.db import models


class QuestionSet(models.Model):
    SUBJECT_CHOICES = [
        ('matematika', 'Matematika'),
        ('ona_tili', 'Ona tili'),
        ('rus_tili', 'Rus tili'),
        ('ingliz_tili', 'Ingliz tili'),
    ]

    title = models.CharField(max_length=200, verbose_name="Test nomi")

    subject = models.CharField(
        max_length=100,
        choices=SUBJECT_CHOICES,
        default='matematika',
        verbose_name="Fan"
    )

    grade = models.PositiveIntegerField(default=4, verbose_name="Sinf")

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class Question(models.Model):
    SUBJECT_CHOICES = [
        ('matematika', 'Matematika'),
        ('ona_tili', 'Ona tili'),
        ('rus_tili', 'Rus tili'),
        ('ingliz_tili', 'Ingliz tili'),
    ]

    ANSWER_CHOICES = [
        ('A', 'A'),
        ('B', 'B'),
        ('C', 'C'),
        ('D', 'D'),
    ]

    question_set = models.ForeignKey(
        QuestionSet,
        on_delete=models.CASCADE,
        related_name="questions",
        null=True,
        blank=True,
        verbose_name="Test bank"
    )

    subject = models.CharField(
        max_length=100,
        choices=SUBJECT_CHOICES,
        default='matematika',
        verbose_name="Fan"
    )

    grade = models.PositiveIntegerField(default=4, verbose_name="Sinf")

    topic = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Mavzu"
    )

    text = models.TextField(verbose_name="Savol matni")

    image = models.ImageField(
        upload_to='questions/',
        blank=True,
        null=True,
        verbose_name="Savol rasmi"
    )

    option_a = models.TextField(verbose_name="A variant")
    option_b = models.TextField(verbose_name="B variant")
    option_c = models.TextField(verbose_name="C variant")
    option_d = models.TextField(verbose_name="D variant")

    correct_answer = models.CharField(
        max_length=1,
        choices=ANSWER_CHOICES,
        verbose_name="To‘g‘ri javob"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Yaratilgan vaqt"
    )

    def __str__(self):
        return self.text[:50]


class GeneratedTest(models.Model):
    question_set = models.ForeignKey(
        QuestionSet,
        on_delete=models.CASCADE,
        related_name="generated_tests",
        null=True,
        blank=True,
        verbose_name="Asosiy test bank"
    )

    title = models.CharField(max_length=200, verbose_name="Test nomi")
    subject = models.CharField(max_length=100, verbose_name="Fan")
    grade = models.PositiveIntegerField(default=4, verbose_name="Sinf")
    question_count = models.PositiveIntegerField(verbose_name="Savollar soni")
    variant_count = models.PositiveIntegerField(verbose_name="Variantlar soni")

    shuffle_options = models.BooleanField(
        default=True,
        verbose_name="Javob variantlarini aralashtirish"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class TestVariant(models.Model):
    generated_test = models.ForeignKey(
        GeneratedTest,
        on_delete=models.CASCADE,
        related_name="variants"
    )

    variant_number = models.PositiveIntegerField(verbose_name="Variant raqami")

    def __str__(self):
        return f"{self.generated_test.title} - Variant {self.variant_number}"


class VariantQuestion(models.Model):
    test_variant = models.ForeignKey(
        TestVariant,
        on_delete=models.CASCADE,
        related_name="questions"
    )

    original_question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE
    )

    order = models.PositiveIntegerField(verbose_name="Tartib raqami")

    text = models.TextField(verbose_name="Savol matni")

    image = models.ImageField(
        upload_to='variant_questions/',
        blank=True,
        null=True,
        verbose_name="Savol rasmi"
    )

    option_a = models.TextField(verbose_name="A variant")
    option_b = models.TextField(verbose_name="B variant")
    option_c = models.TextField(verbose_name="C variant")
    option_d = models.TextField(verbose_name="D variant")

    correct_answer = models.CharField(max_length=1, verbose_name="To‘g‘ri javob")

    def __str__(self):
        return f"{self.test_variant} | {self.order}-savol"