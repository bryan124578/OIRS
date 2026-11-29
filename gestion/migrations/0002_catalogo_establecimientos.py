import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("gestion", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="Establecimiento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=120, unique=True)),
                ("activo", models.BooleanField(default=True)),
            ],
            options={
                "ordering": ["nombre"],
                "verbose_name_plural": "establecimientos",
                "constraints": [
                    models.CheckConstraint(
                        condition=~models.Q(nombre=""), name="gestion_establecimiento_nombre_no_vacio",
                    ),
                ],
            },
        ),
        migrations.RenameField("Requerimiento", "establecimiento", "establecimiento_original"),
        migrations.AlterField("Requerimiento", "establecimiento_original", models.CharField(editable=False, max_length=120)),
        migrations.AddField(
            model_name="requerimiento",
            name="establecimiento",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="requerimientos", to="gestion.establecimiento",
            ),
        ),
    ]
