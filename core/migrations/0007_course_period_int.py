import re
import django.core.validators
from django.db import migrations, models


def normalize_period_strings(apps, schema_editor):
    Course = apps.get_model("core", "Course")
    for course in Course.objects.all():
        match = re.search(r"\d+", str(course.period or ""))
        num = int(match.group(0)) if match else 1
        course.period = str(max(1, num))
        course.save(update_fields=["period"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0006_course_period"),
    ]

    operations = [
        migrations.RunPython(normalize_period_strings, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="course",
            name="period",
            field=models.PositiveSmallIntegerField(
                default=1,
                validators=[django.core.validators.MinValueValidator(1)],
            ),
        ),
    ]
