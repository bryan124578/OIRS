from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestion.models import AsignacionEstablecimiento, Establecimiento
from gestion.roles import COORDINACION_DSM, COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO


CUENTAS = (("coordinador_dsm", COORDINACION_DSM, None),) + tuple(
    (f"{prefijo}_{sufijo}", rol, sede)
    for sufijo, sede in (
        ("plc", "CESFAM Padre Las Casas"),
        ("pulmahue", "CESFAM Pulmahue"),
        ("conunhuenu", "CESFAM Conunhuenu"),
    )
    for prefijo, rol in (("oirs", COORDINACION_ESTABLECIMIENTO), ("director", DIRECCION_ESTABLECIMIENTO))
)


class Command(BaseCommand):
    help = "Prepara las cuentas de demostración nuevas con contraseña inutilizable."

    @transaction.atomic
    def handle(self, *args, **options):
        roles = {grupo.name: grupo for grupo in Group.objects.filter(name__in={rol for _, rol, _ in CUENTAS})}
        sedes = {sede.nombre: sede for sede in Establecimiento.objects.filter(
            nombre__in={sede for _, _, sede in CUENTAS if sede}, activo=True,
        )}
        for _, rol, sede in CUENTAS:
            if rol not in roles or (sede and sede not in sedes):
                raise CommandError("Falta un grupo OIRS o un establecimiento activo esperado.")
        usuarios = get_user_model()
        for nombre, rol, sede in CUENTAS:
            if usuarios.objects.filter(username=nombre).exists():
                self.stdout.write(f"{nombre}: existente, conservada.")
                continue
            usuario = usuarios.objects.create_user(username=nombre)
            usuario.groups.add(roles[rol])
            if sede:
                AsignacionEstablecimiento.objects.create(usuario=usuario, establecimiento=sedes[sede])
            self.stdout.write(f"{nombre}: creada con contraseña inutilizable. Configúrala con changepassword.")
