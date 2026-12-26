from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("exams", "0012_scan_name_review")]
    operations = [
        migrations.AddField(
            model_name="wordnativescanresult",
            name="student_name_preview",
            field=models.TextField(blank=True, default=""),
        ),
    ]
