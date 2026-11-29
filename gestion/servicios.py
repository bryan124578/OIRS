from django.db import transaction
from django.utils import timezone

from .models import HistorialRequerimiento, NotificacionInterna, Requerimiento, Solicitante
from .notificaciones import alcances_destinatarios, notificar_requerimiento
from .operaciones import candidatos_responsables


@transaction.atomic
def guardar_requerimiento(registro, responsable=None, *, datos_solicitante=None):
    if registro._state.adding:
        _guardar_con_historial(registro, None, responsable)
        if datos_solicitante is not None:
            Solicitante.objects.create(requerimiento=registro, **datos_solicitante)
        destinatarios = alcances_destinatarios()
        notificar_requerimiento(registro, NotificacionInterna.Tipo.NUEVO, destinatarios)
        if not registro.responsable_gestion_id and not candidatos_responsables(registro):
            notificar_requerimiento(registro, NotificacionInterna.Tipo.SIN_ENCARGADO,
                                   [(pk, alcance) for pk, alcance in destinatarios if alcance is None])
        return registro

    anterior = Requerimiento.objects.select_for_update().get(pk=registro.pk)
    registro.correo_verificado = anterior.correo_verificado and anterior.correo_ciudadano == registro.correo_ciudadano
    for campo in ("estado", "resuelto_en", "etapa", "responsable_gestion_id", "establecimiento_id"):
        setattr(registro, campo, getattr(anterior, campo))
    registro.save()
    return registro


@transaction.atomic
def cambiar_estado_requerimiento(identificador, estado, responsable):
    registro = Requerimiento.objects.select_for_update().filter(pk=identificador).first()
    if registro is None or registro.estado == estado:
        return registro

    anterior = registro.estado
    registro.estado = estado
    _guardar_con_historial(registro, anterior, responsable, update_fields=["estado", "resuelto_en"])
    return registro


def _guardar_con_historial(registro, estado_anterior, responsable, update_fields=None):
    fecha = timezone.now()
    registro.resuelto_en = fecha if registro.estado == Requerimiento.Estado.RESUELTO else None
    registro.save(update_fields=update_fields)
    HistorialRequerimiento.objects.create(
        requerimiento=registro,
        accion=HistorialRequerimiento.Accion.CREACION if estado_anterior is None else HistorialRequerimiento.Accion.CAMBIO_ESTADO,
        responsable=responsable,
        fecha=fecha,
        estado_anterior=estado_anterior,
        estado_nuevo=registro.estado,
    )
