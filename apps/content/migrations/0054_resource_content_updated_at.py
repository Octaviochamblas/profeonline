from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("content", "0053_contentsyncstate")]

    operations = [
        migrations.AddField(
            model_name="resource",
            name="content_updated_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
