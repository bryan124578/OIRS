from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestion.models import NotificacionInterna, Requerimiento
from gestion.notificaciones import alcances_destinatarios, notificar_requerimiento
from gestion.plazos import CalendarioPlazos, SituacionPlazo


TIPOS_ALERTA = {
    SituacionPlazo.PROXIMO: NotificacionInterna.Tipo.PROXIMO,
    SituacionPlazo.VENCIDO: NotificacionInterna.Tipo.VENCIDO,
}


class Command(BaseCommand):
    help = "Genera alertas internas para requerimientos abiertos próximos a vencer o vencidos."

    def add_arguments(self, parser):
        parser.add_argument("--requerimiento", type=int, help="Restringe la detección al ID indicado.")

    def handle(self, *args, **options):
        identificador = options["requerimiento"]
        if identificador is not None and not 0 < identificador <= 2**63 - 1:
            raise CommandError("El ID de requerimiento debe ser válido.")

        registros = Requerimiento.objects.filter(estado__in=(
            Requerimiento.Estado.PENDIENTE, Requerimiento.Estado.EN_PROCESO,
        )).only("estado", "creado_en", "resuelto_en", "establecimiento")
        if identificador is not None:
            registros = registros.filter(pk=identificador)

        calendario = CalendarioPlazos.desde_base()
        destinatarios = alcances_destinatarios()
        revisados = creadas = 0
        for registro in registros.iterator():
            revisados += 1
            _, situacion, _ = calendario.situacion(registro.creado_en, registro.estado, registro.resuelto_en)
            if situacion not in TIPOS_ALERTA:
                continue
            with transaction.atomic():
                vigente = registros.select_for_update().filter(pk=registro.pk).first()
                if vigente is None:
                    continue
                _, situacion, _ = calendario.situacion(vigente.creado_en, vigente.estado, vigente.resuelto_en)
                tipo = TIPOS_ALERTA.get(situacion)
                if tipo is not None:
                    creadas += notificar_requerimiento(vigente, tipo, destinatarios)

        self.stdout.write(f"Requerimientos revisados: {revisados}. Notificaciones nuevas: {creadas}.")
