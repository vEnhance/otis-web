from django.db import migrations, models


def set_slug_to_pk(apps, schema_editor):
    Survey = apps.get_model("surveys", "Survey")
    for survey in Survey.objects.all():
        survey.slug = str(survey.pk)
        survey.save(update_fields=("slug",))


class Migration(migrations.Migration):
    dependencies = [
        ("surveys", "0003_survey_achievement_awarded_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="survey",
            name="slug",
            field=models.SlugField(help_text="Slug for the survey URL", null=True),
        ),
        migrations.RunPython(set_slug_to_pk, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="survey",
            name="slug",
            field=models.SlugField(help_text="Slug for the survey URL", unique=True),
        ),
    ]
