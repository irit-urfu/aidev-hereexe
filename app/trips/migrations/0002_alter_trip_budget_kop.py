from django.db import migrations
import trips.models


class Migration(migrations.Migration):
    dependencies = [
        ("trips", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="trip",
            name="budget_kop",
            field=trips.models.UnboundedDecimalField(
                blank=True,
                null=True,
            ),
        ),
    ]
