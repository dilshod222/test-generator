from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("telegram_app", "0003_chatstate")]
    operations = [migrations.CreateModel(name="AllowedUser", fields=[
        ("user_id", models.BigIntegerField(primary_key=True, serialize=False)),
        ("created_at", models.DateTimeField(auto_now_add=True)),
    ])]
