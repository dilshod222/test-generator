from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('telegram_app', '0002_minitest_monitoring')]
    operations = [migrations.CreateModel(name='ChatState', fields=[
        ('owner_id', models.BigIntegerField(primary_key=True, serialize=False)),
        ('data', models.JSONField(default=dict)),
        ('updated_at', models.DateTimeField(auto_now=True)),
    ])]
