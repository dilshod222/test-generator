from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("exams", "0013_scan_name_preview")]
    operations = [
        migrations.RemoveField(model_name="wordnativescanresult", name="student_name_preview"),
    ]
