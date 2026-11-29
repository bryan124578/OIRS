import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("gestion", "0003_asociar_establecimientos")]

    operations = [
        migrations.AlterField(
            model_name="requerimiento",
            name="establecimiento",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="requerimientos", to="gestion.establecimiento",
            ),
        ),
    ]
