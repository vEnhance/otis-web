from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("hanabi", "0008_alter_hanabireplay_spades_score"),
    ]

    operations = [
        migrations.AddField(
            model_name="hanabicontest",
            name="variant_recipe",
            field=models.CharField(
                default="",
                help_text="The variant's recipe on hanab.live, such as r-y-g-b-p.",
                max_length=128,
            ),
            preserve_default=False,
        ),
    ]
