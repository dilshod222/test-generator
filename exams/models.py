from django.conf import settings
from django.db import models

from .scope import OwnedBySessionManager, OwnedByTestManager, OwnedManager, default_owner_id


class QuestionSet(models.Model):
    SUBJECT_CHOICES = [
        ("math", "Matematika"),
        ("english", "Ingliz tili"),
        ("russian", "Rus tili"),
        ("uzbek", "Ona tili"),
        ("other", "Boshqa"),
    ]

    title = models.CharField(max_length=255)

    subject = models.CharField(
        max_length=50,
        choices=SUBJECT_CHOICES,
        default="math",
    )

    grade = models.PositiveIntegerField(default=4)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Question(models.Model):
    ANSWER_CHOICES = [
        ("A", "A"),
        ("B", "B"),
        ("C", "C"),
        ("D", "D"),
    ]

    question_set = models.ForeignKey(
        QuestionSet,
        on_delete=models.CASCADE,
        related_name="questions",
    )

    subject = models.CharField(
        max_length=50,
        choices=QuestionSet.SUBJECT_CHOICES,
        default="math",
    )

    grade = models.PositiveIntegerField(default=4)

    text = models.TextField()
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()

    correct_answer = models.CharField(
        max_length=1,
        choices=ANSWER_CHOICES,
    )

    image = models.ImageField(
        upload_to="questions/",
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.question_set.title} - Question {self.id}"


class GeneratedTest(models.Model):
    title = models.CharField(max_length=255)

    question_set = models.ForeignKey(
        QuestionSet,
        on_delete=models.CASCADE,
        related_name="generated_tests",
        blank=True,
        null=True,
    )

    subject = models.CharField(
        max_length=50,
        choices=QuestionSet.SUBJECT_CHOICES,
        default="math",
    )

    grade = models.PositiveIntegerField(default=4)

    question_count = models.PositiveIntegerField(default=0)
    variant_count = models.PositiveIntegerField(default=1)

    shuffle_options = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class TestVariant(models.Model):
    generated_test = models.ForeignKey(
        GeneratedTest,
        on_delete=models.CASCADE,
        related_name="variants",
    )

    variant_number = models.PositiveIntegerField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["variant_number"]
        unique_together = ("generated_test", "variant_number")

    def __str__(self):
        return f"{self.generated_test.title} - Variant {self.variant_number}"


class VariantQuestion(models.Model):
    variant = models.ForeignKey(
        TestVariant,
        on_delete=models.CASCADE,
        related_name="questions",
    )

    original_question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name="variant_questions",
        blank=True,
        null=True,
    )

    order = models.PositiveIntegerField()

    text = models.TextField()
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()

    correct_answer = models.CharField(
        max_length=1,
        choices=Question.ANSWER_CHOICES,
    )

    image = models.ImageField(
        upload_to="variant_questions/",
        blank=True,
        null=True,
    )

    class Meta:
        ordering = ["order"]
        unique_together = ("variant", "order")

    def __str__(self):
        return f"{self.variant} - Question {self.order}"


class WordNativeMonitoring(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                              editable=False, related_name="+", default=default_owner_id)

    objects = OwnedManager()

    title = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "title"]

    def __str__(self):
        return self.title


class WordNativeTest(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True,
                              editable=False, related_name="+", default=default_owner_id)

    objects = OwnedManager()

    source_questions = models.JSONField(default=dict, blank=True, editable=False)
    SUBJECT_CHOICES = [
        ("math", "Matematika"),
        ("english", "Ingliz tili"),
        ("russian", "Rus tili"),
        ("uzbek", "Ona tili"),
        ("other", "Boshqa"),
    ]

    title = models.CharField(max_length=255)

    monitoring = models.ForeignKey(
        WordNativeMonitoring,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="tests",
    )

    subject = models.CharField(
        max_length=50,
        choices=SUBJECT_CHOICES,
        default="math",
    )

    original_file = models.FileField(
        upload_to="word_native/originals/",
    )

    variant_count = models.PositiveIntegerField(default=1)
    question_count = models.PositiveIntegerField(default=0)

    shuffle_questions = models.BooleanField(default=True)
    shuffle_options = models.BooleanField(default=True)
    include_answer_sheet = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class WordNativeVariant(models.Model):
    objects = OwnedByTestManager()

    native_test = models.ForeignKey(
        WordNativeTest,
        on_delete=models.CASCADE,
        related_name="variants",
    )

    variant_number = models.PositiveIntegerField()

    student_id_number = models.PositiveIntegerField(
        blank=True,
        null=True,
        help_text="O‘quvchi ID raqami. Javob varaqasida 4 xonali blokda belgilanadi.",
    )

    student_full_name = models.CharField(
        max_length=255,
        blank=True,
        help_text="Familiya va ism. Masalan: Karimov Ali.",
    )

    docx_file = models.FileField(
        upload_to="word_native/variants/",
        blank=True,
        null=True,
    )

    answer_key = models.JSONField(default=dict)
    answer_rows = models.JSONField(default=list)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["variant_number"]
        unique_together = ("native_test", "variant_number")

    def __str__(self):
        return f"{self.native_test.title} - Variant {self.variant_number}"



class WordNativeScanSession(models.Model):
    objects = OwnedByTestManager()

    native_test = models.ForeignKey(
        WordNativeTest,
        on_delete=models.CASCADE,
        related_name="scan_sessions",
    )

    upload_file = models.FileField(
        upload_to="word_native/scans/",
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.native_test.title} - Scan session {self.id}"


class WordNativeScanResult(models.Model):
    objects = OwnedBySessionManager()

    STATUS_CHOICES = [
        ("ok", "OK"),
        ("error", "Error"),
    ]

    session = models.ForeignKey(
        WordNativeScanSession,
        on_delete=models.CASCADE,
        related_name="results",
    )

    variant = models.ForeignKey(
        WordNativeVariant,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="scan_results",
    )

    file_name = models.CharField(max_length=255)

    student_first_name = models.CharField(max_length=100, blank=True, default="")
    student_family_name = models.CharField(max_length=100, blank=True, default="")

    student_name_needs_review = models.BooleanField(default=True)

    detected_variant_number = models.PositiveIntegerField(blank=True, null=True)
    detected_id_number = models.PositiveIntegerField(blank=True, null=True)

    detected_answers = models.JSONField(default=dict)
    manual_answer_corrections = models.JSONField(default=dict, blank=True)

    total_questions = models.PositiveIntegerField(default=0)
    correct_count = models.PositiveIntegerField(default=0)
    wrong_count = models.PositiveIntegerField(default=0)
    blank_count = models.PositiveIntegerField(default=0)
    multiple_count = models.PositiveIntegerField(default=0)

    wrong_questions = models.JSONField(default=list)
    blank_questions = models.JSONField(default=list)
    multiple_questions = models.JSONField(default=list)

    score_percent = models.FloatField(default=0)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="ok",
    )

    error_message = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.file_name} - {self.correct_count}/{self.total_questions}"


class StoredProjectFile(models.Model):
    """Serverda Word fayllarini doimiy bazada saqlash uchun."""
    name = models.CharField(max_length=500, primary_key=True)
    data = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)
