from django.conf import settings
from django.core.management.base import BaseCommand

from gestion.correo import procesar_aviso
from gestion.models import AvisoCorreoInterno


class Command(BaseCommand):
    help = "Procesa avisos internos pendientes o fallidos con un máximo de tres intentos."

    def handle(self, *args, **options):
        if not settings.OIRS_AVISOS_INTERNOS_CORREO:
            self.stdout.write("Avisos internos por correo deshabilitados.")
            return
        estados = AvisoCorreoInterno.Estado
        ids = list(AvisoCorreoInterno.objects.filter(estado__in=(estados.PENDIENTE, estados.FALLIDO), intentos__lt=3)
                   .order_by("pk").values_list("pk", flat=True)[:200])
        aceptados = sum(procesar_aviso(pk) for pk in ids)
        self.stdout.write(f"Avisos revisados: {len(ids)}. Aceptados por el backend: {aceptados}.")
