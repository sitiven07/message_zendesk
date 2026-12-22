from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="agent",
            name="role",
            field=models.CharField(
                choices=[("admin", "Administrador"), ("operator", "Operador")],
                default="operator",
                max_length=20,
            ),
        ),
    ]
