from unicodedata import normalize

from django.db import migrations


OPCIONES_PROTOTIPO = (
    "CESFAM Padre Las Casas",
    "CESFAM Pulmahue",
    "CESFAM Conunhuenu",
    "Otro / No corresponde",
)


def asociar_establecimientos(apps, schema_editor):
    alias = schema_editor.connection.alias
    requerimientos = apps.get_model("gestion", "Requerimiento").objects.using(alias)
    establecimientos = apps.get_model("gestion", "Establecimiento").objects.using(alias)
    historicos = set(requerimientos.order_by().values_list("establecimiento_original", flat=True).distinct())
    nombres = historicos | set(OPCIONES_PROTOTIPO)
    claves = {normalize("NFC", nombre).casefold() for nombre in nombres}
    if any(not nombre or nombre != nombre.strip() for nombre in nombres) or len(claves) != len(nombres):
        raise ValueError("El catálogo contiene nombres vacíos o variantes ambiguas. Revisa los datos antes de migrar.")

    for nombre in sorted(nombres):
        establecimiento, _ = establecimientos.get_or_create(nombre=nombre)
        if nombre in historicos:
            requerimientos.filter(establecimiento_original=nombre).update(establecimiento_id=establecimiento.pk)
    if requerimientos.filter(establecimiento_id__isnull=True).exists():
        raise ValueError("Hay requerimientos sin establecimiento asociado.")


class Migration(migrations.Migration):
    dependencies = [("gestion", "0002_catalogo_establecimientos")]

    operations = [migrations.RunPython(asociar_establecimientos, migrations.RunPython.noop)]
