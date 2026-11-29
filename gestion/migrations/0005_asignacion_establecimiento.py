import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def habilitar_lectura_local(apps, schema_editor):
    alias = schema_editor.connection.alias
    grupos = apps.get_model("auth", "Group").objects.using(alias).filter(name__in=[
        "OIRS · Coordinador OIRS de establecimiento",
        "OIRS · Director de establecimiento",
    ])
    if not grupos.exists():
        return
    tipo, _ = apps.get_model("contenttypes", "ContentType").objects.using(alias).get_or_create(
        app_label="gestion", model="requerimiento",
    )
    permiso, _ = apps.get_model("auth", "Permission").objects.using(alias).get_or_create(
        content_type=tipo, codename="view_requerimiento", defaults={"name": "Can view requerimiento"},
    )
    for grupo in grupos:
        grupo.permissions.add(permiso)


class Migration(migrations.Migration):
    dependencies = [("gestion", "0004_establecimiento_obligatorio"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name="AsignacionEstablecimiento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("establecimiento", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, to="gestion.establecimiento",
                )),
                ("usuario", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={
                "verbose_name": "asignación de establecimiento",
                "verbose_name_plural": "asignaciones de establecimientos",
                "constraints": [
                    models.UniqueConstraint(fields=("usuario", "establecimiento"), name="gestion_asignacion_usuario_est_unica"),
                ],
            },
        ),
        migrations.RunPython(habilitar_lectura_local, migrations.RunPython.noop),
    ]
