from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestion.roles import PERMISOS_POR_ROL


class Command(BaseCommand):
    help = "Crea los grupos preliminares de OIRS sin modificar grupos ni usuarios existentes."

    @transaction.atomic
    def handle(self, *args, **options):
        permisos = {
            permiso.codename: permiso for permiso in Permission.objects.filter(
                content_type__app_label="gestion",
                content_type__model="requerimiento",
            )
        }
        necesarios = {codigo for codigos in PERMISOS_POR_ROL.values() for codigo in codigos}
        if necesarios - permisos.keys():
            raise CommandError("Faltan permisos de Django para el modelo Requerimiento.")
        for nombre, codigos in PERMISOS_POR_ROL.items():
            grupo, creado = Group.objects.get_or_create(name=nombre)
            if creado:
                grupo.permissions.set([permisos[codigo] for codigo in codigos])
            self.stdout.write(f"{nombre}: {'creado' if creado else 'ya existe, sin cambios'}")
