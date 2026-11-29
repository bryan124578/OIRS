from django.contrib.auth import get_user_model
from django.db import transaction

from .models import EventoResolucion, GestionInterna, NotificacionInterna, Requerimiento
from .notificaciones import notificar_requerimiento
from .roles import COORDINACION_DSM, COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO, ROLES_ESTABLECIMIENTO, alcance_requerimientos, establecimientos_asignados, grupos_oirs, puede_coordinar_globalmente


def puede_delegar(usuario, registro):
    grupos = grupos_oirs(usuario)
    alcance = alcance_requerimientos(usuario, grupos)
    etapas = Requerimiento.Etapa
    autoridad = (
        puede_coordinar_globalmente(usuario, grupos)
        or (alcance is not None and registro.establecimiento_id in alcance and DIRECCION_ESTABLECIMIENTO in grupos)
    )
    if not autoridad:
        return False
    if registro.etapa in (etapas.APROBADA, etapas.RESPONDIDO):
        return not registro.responsable_gestion_id or not encargado_habilitado(registro.responsable_gestion, registro)
    return registro.etapa in ("", etapas.RECIBIDO, etapas.REVISION, etapas.GESTION) and registro.estado != Requerimiento.Estado.RESUELTO


def candidatos_responsables(registro):
    personas = get_user_model().objects.filter(is_active=True)
    if registro.establecimiento.nombre == "Otro / No corresponde":
        personas = personas.filter(groups__name=COORDINACION_DSM)
    else:
        personas = personas.filter(groups__name=COORDINACION_ESTABLECIMIENTO,
                                   pk__in=registro.establecimiento.asignacionestablecimiento_set.values("usuario_id"))
    return [persona for persona in personas.exclude(pk=registro.responsable_gestion_id).order_by("username")
            if encargado_habilitado(persona, registro)]


def encargado_habilitado(usuario, registro):
    grupos = grupos_oirs(usuario)
    alcance = alcance_requerimientos(usuario, grupos)
    if registro.establecimiento.nombre == "Otro / No corresponde":
        return alcance is None and COORDINACION_DSM in grupos and not grupos & ROLES_ESTABLECIMIENTO
    if usuario.is_superuser and COORDINACION_ESTABLECIMIENTO in grupos and alcance is None:
        alcance = establecimientos_asignados(usuario)
    return (
        alcance is not None and registro.establecimiento_id in alcance
        and COORDINACION_ESTABLECIMIENTO in grupos
    )


def puede_operar(usuario, registro):
    return registro.estado != Requerimiento.Estado.RESUELTO and encargado_habilitado(usuario, registro)


def avisar_responsable(registro, actor, destino, accion):
    evento = EventoResolucion.objects.create(requerimiento=registro, autor=actor, accion=accion)
    notificar_requerimiento(registro, NotificacionInterna.Tipo.ASIGNACION,
                           [(destino.pk, alcance_requerimientos(destino))], evento=evento)


@transaction.atomic
def operar_requerimiento(usuario, pk, operacion, datos):
    registro = Requerimiento.objects.select_for_update().filter(pk=pk).first()
    if operacion == "delegar":
        if not registro or not puede_delegar(usuario, registro):
            return 404
        destino = next((persona for persona in candidatos_responsables(registro) if persona.pk == datos["destino"]), None)
        if destino is None:
            return 400
        previo = registro.responsable_gestion
        registro.responsable_gestion = destino
        if registro.etapa not in (Requerimiento.Etapa.APROBADA, Requerimiento.Etapa.RESPONDIDO):
            registro.etapa = Requerimiento.Etapa.REVISION
        registro.save(update_fields=["responsable_gestion", "etapa"])
        GestionInterna.objects.create(
            requerimiento=registro, autor=usuario, tipo=GestionInterna.Tipo.ASIGNACION,
            descripcion=datos["motivo"], accion="Delegación de responsabilidad",
            resultado=f"{previo.get_username() if previo else 'Sin responsable'} → {destino.get_username()}",
        )
        avisar_responsable(registro, usuario, destino, "delegar")
        return 201
    if registro is None or not puede_operar(usuario, registro):
        return 404
    if operacion == "asumir":
        if registro.responsable_gestion_id == usuario.pk:
            return 200
        if registro.responsable_gestion_id is not None:
            return 409
        registro.responsable_gestion = usuario
        registro.etapa = registro.etapa or Requerimiento.Etapa.REVISION
        if registro.etapa == Requerimiento.Etapa.RECIBIDO:
            registro.etapa = Requerimiento.Etapa.REVISION
        registro.save(update_fields=["responsable_gestion", "etapa"])
        GestionInterna.objects.create(
            requerimiento=registro, autor=usuario, tipo=GestionInterna.Tipo.ASIGNACION,
            descripcion="Asignación directa", accion="Asumió la responsabilidad", resultado="Responsable asignado",
        )
        avisar_responsable(registro, usuario, usuario, "asumir")
        return 201
    if registro.responsable_gestion_id != usuario.pk:
        return 403
    GestionInterna.objects.create(requerimiento=registro, autor=usuario, **datos)
    return 201
