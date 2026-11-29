from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.db import transaction
from django.utils import timezone

from .models import (
    ComunicacionResolucion, Establecimiento, EventoResolucion, GestionInterna, HistorialRequerimiento,
    NotificacionInterna, Requerimiento, RespuestaInstitucional, Solicitante,
)
from .notificaciones import alcances_destinatarios, notificar_requerimiento
from .operaciones import encargado_habilitado
from .roles import COORDINACION_DSM, DIRECCION_ESTABLECIMIENTO, ROLES_ESTABLECIMIENTO, alcance_requerimientos, aplicar_alcance, establecimientos_asignados, grupos_oirs, puede_coordinar_globalmente


Etapa = Requerimiento.Etapa
Estado = Requerimiento.Estado
Revision = RespuestaInstitucional.Situacion
Comunicacion = ComunicacionResolucion.Resultado
Alerta = NotificacionInterna.Tipo
RESULTADOS = ("Solucionado", "Parcialmente solucionado", "Sin solución", "No corresponde", "Derivado")
CAMPOS = ("investigacion", "antecedentes", "acciones", "resultado", "justificacion", "respuesta", "medio")
MEDIOS = (*Solicitante.Medio.values, "OTRO")


class ErrorFlujo(ValueError):
    pass


def texto(datos, campo, obligatorio=True):
    valor = datos.get(campo, "")
    if not isinstance(valor, str) or "\x00" in valor or any(0xD800 <= ord(c) <= 0xDFFF for c in valor):
        raise ErrorFlujo(f"El campo {campo} no es válido.")
    valor = valor.strip()
    if len(valor) > 4000 or obligatorio and not valor:
        raise ErrorFlujo(f"Completa el campo {campo} con hasta 4000 caracteres.")
    return valor


def puede_revisar(usuario, registro):
    grupos = grupos_oirs(usuario)
    alcance = alcance_requerimientos(usuario, grupos)
    if registro.establecimiento.nombre == "Otro / No corresponde":
        return (
            alcance is None and COORDINACION_DSM in grupos
            and not grupos & ROLES_ESTABLECIMIENTO
            and usuario.has_perm("gestion.review_respuesta_municipal")
        )
    if usuario.is_superuser and DIRECCION_ESTABLECIMIENTO in grupos and alcance is None:
        alcance = establecimientos_asignados(usuario)
    return DIRECCION_ESTABLECIMIENTO in grupos and alcance is not None and registro.establecimiento_id in alcance


def puede_reabrir(usuario, registro):
    grupos = grupos_oirs(usuario)
    return puede_coordinar_globalmente(usuario, grupos) or puede_revisar(usuario, registro)


def cerrado_o_resuelto_historico(registro):
    return registro.etapa == Etapa.CERRADO or (not registro.etapa and registro.estado == Estado.RESUELTO)


def acciones_disponibles(usuario, registro, respuesta):
    acciones = []
    etapa = registro.etapa
    encargado = registro.responsable_gestion_id == usuario.pk and encargado_habilitado(usuario, registro)
    if encargado and (etapa in (Etapa.REVISION, Etapa.GESTION, Etapa.RECIBIDO) or not etapa and registro.estado != Estado.RESUELTO):
        acciones.append("borrador")
        if etapa == Etapa.GESTION and respuesta and respuesta.situacion == Revision.BORRADOR:
            acciones.append("enviar_revision")
    if puede_revisar(usuario, registro) and etapa == Etapa.APROBACION and respuesta and respuesta.autor_id != usuario.pk:
        acciones.extend(("aprobar", "devolver"))
    if encargado and etapa == Etapa.APROBADA:
        acciones.append("comunicar")
        if registro.correo_ciudadano and registro.correo_verificado:
            acciones.append("correo")
    if encargado and etapa == Etapa.RESPONDIDO:
        acciones.append("cerrar")
    if cerrado_o_resuelto_historico(registro) and puede_reabrir(usuario, registro):
        acciones.append("reabrir")
    if registro.estado != Estado.RESUELTO and puede_coordinar_globalmente(usuario):
        acciones.append("reasignar")
    return acciones


def orientacion_resolucion(usuario, registro, acciones):
    etapa = registro.etapa
    if cerrado_o_resuelto_historico(registro):
        base = "Este expediente figura como resuelto histórico." if not etapa else "Este expediente está cerrado."
        return base + (" Indica el motivo en Reabrir expediente." if "reabrir" in acciones else
                       " La dirección de la sede o la coordinación DSM autorizada puede reabrirlo con un motivo.")
    if etapa == Etapa.RESPONDIDO:
        return ("Ya se registró la comunicación efectiva. Usa Cerrar expediente para finalizar." if "cerrar" in acciones else
                "El responsable habilitado debe cerrar el expediente. Si perdió su acceso, la dirección o la coordinación DSM puede sustituirlo.")
    if etapa == Etapa.APROBADA:
        return ("Registra una comunicación efectiva y describe su evidencia. Después se habilitará el cierre."
                if "comunicar" in acciones else "El responsable habilitado debe registrar una comunicación efectiva con evidencia.")
    if etapa == Etapa.APROBACION:
        return ("Revisa la versión enviada. Puedes aprobarla o devolverla con observaciones." if "aprobar" in acciones else
                "La respuesta está pendiente de revisión por una cuenta autorizada distinta de la que la redactó.")
    if "borrador" in acciones:
        if not registro.gestiones.exclude(tipo=GestionInterna.Tipo.ASIGNACION).exists():
            return "Antes de enviar a revisión, usa Registrar investigación o gestión. Una asignación por sí sola no acredita la investigación."
        if "enviar_revision" not in acciones:
            return "La gestión está registrada. Completa y guarda el borrador para habilitar el envío a revisión."
        return "Comprueba que el borrador incluya investigación, antecedentes, acciones, resultado, respuesta y medio. Si el resultado fue Sin solución o Derivado, añade la justificación y vuelve a guardar antes de enviar."
    if not registro.responsable_gestion_id:
        return "El caso está sin responsable. Un coordinador habilitado puede asumirlo y la dirección de la sede o la coordinación DSM puede asignarlo."
    if not encargado_habilitado(registro.responsable_gestion, registro):
        return "La cuenta asignada ya no puede tramitar este expediente. La dirección de la sede o coordinación DSM puede asignar otro responsable."
    return "El responsable asignado registra las gestiones y prepara la respuesta para revisión."


def registrar_evento(registro, usuario, accion, respuesta=None, detalle=""):
    return EventoResolucion.objects.create(
        requerimiento=registro, autor=usuario, accion=accion, respuesta=respuesta, detalle=detalle,
    )


def alertar(evento, tipo, elegible):
    destinatarios = dict(alcances_destinatarios())
    permitidos = [
        (usuario.pk, destinatarios[usuario.pk])
        for usuario in get_user_model().objects.filter(pk__in=destinatarios)
        if elegible(usuario)
    ]
    return notificar_requerimiento(evento.requerimiento, tipo, permitidos, evento=evento)


def proyectar(registro, etapa, usuario):
    anterior = registro.estado
    registro.etapa = etapa
    if etapa in (Etapa.RESPONDIDO, Etapa.CERRADO):
        registro.estado = Estado.RESUELTO
        if etapa == Etapa.RESPONDIDO:
            registro.resuelto_en = timezone.now()
    else:
        registro.estado = Estado.EN_PROCESO
        registro.resuelto_en = None
    registro.save(update_fields=["etapa", "estado", "resuelto_en"])
    if anterior != registro.estado:
        HistorialRequerimiento.objects.create(
            requerimiento=registro, responsable=usuario, accion=HistorialRequerimiento.Accion.CAMBIO_ESTADO,
            estado_anterior=anterior, estado_nuevo=registro.estado,
        )


def enviar_correo_en_cola(pk, cierre=False):
    if not ComunicacionResolucion.objects.filter(pk=pk, resultado=Comunicacion.PENDIENTE).update(resultado=Comunicacion.EN_ENVIO):
        return
    aviso = ComunicacionResolucion.objects.select_related("respuesta__requerimiento", "autor").get(pk=pk)
    registro = aviso.respuesta.requerimiento
    try:
        enviado = 0
        etapa_valida = registro.etapa == Etapa.CERRADO if cierre else registro.etapa in (Etapa.APROBADA, Etapa.RESPONDIDO, Etapa.CERRADO)
        if registro.correo_verificado and registro.correo_ciudadano == aviso.destinatario and etapa_valida:
            enviado = send_mail(
                "OIRS · Cierre del expediente" if cierre else "OIRS · Respuesta institucional disponible",
                render_to_string("correo/cierre.txt" if cierre else "correo/respuesta_disponible.txt",
                                 {"folio": f"PLC-{registro.pk:04d}"}),
                None, [aviso.destinatario],
            )
        resultado = Comunicacion.ACEPTADA if enviado == 1 else Comunicacion.FALLIDA
    except Exception:
        resultado = Comunicacion.FALLIDA
    with transaction.atomic():
        aviso.resultado = resultado
        aviso.procesada_en = timezone.now()
        aviso.save(update_fields=["resultado", "procesada_en"])
        evento = registrar_evento(registro, aviso.autor, "correo_cierre_resultado" if cierre else "correo_resultado", aviso.respuesta, resultado)
        if resultado == Comunicacion.FALLIDA:
            alertar(evento, Alerta.FALLO_CORREO, lambda u: u.pk == aviso.autor_id)


def programar_correo(usuario, registro, respuesta, *, cierre=False):
    aviso = ComunicacionResolucion.objects.create(
        respuesta=respuesta, autor=usuario, medio="CORREO", resultado=Comunicacion.PENDIENTE,
        destinatario=registro.correo_ciudadano,
    )
    transaction.on_commit(lambda: enviar_correo_en_cola(aviso.pk, cierre=cierre))


@transaction.atomic
def ejecutar(usuario, pk, accion, datos):
    alcance = alcance_requerimientos(usuario)
    registro = aplicar_alcance(Requerimiento.objects.select_for_update(), alcance).filter(pk=pk).first()
    if registro is None:
        return 404
    respuesta = registro.respuestas.order_by("-version").first()
    if accion not in acciones_disponibles(usuario, registro, respuesta):
        return 403

    detalle = ""
    if accion == "borrador":
        contenido = {campo: texto(datos, campo, False) for campo in CAMPOS}
        if registro.etapa == Etapa.GESTION and respuesta and respuesta.situacion == Revision.BORRADOR:
            if respuesta.autor_id != usuario.pk:
                return 403
            respuesta.contenido = contenido
            respuesta.save(update_fields=["contenido"])
        else:
            respuesta = RespuestaInstitucional.objects.create(
                requerimiento=registro, autor=usuario, version=respuesta.version + 1 if respuesta else 1,
                contenido=contenido,
            )
        proyectar(registro, Etapa.GESTION, usuario)
    elif accion == "enviar_revision":
        if respuesta.autor_id != usuario.pk:
            return 403
        for campo in CAMPOS:
            if campo != "justificacion":
                texto(respuesta.contenido, campo)
        if respuesta.contenido["resultado"] not in RESULTADOS or respuesta.contenido["medio"] not in MEDIOS:
            raise ErrorFlujo("Selecciona un resultado y un medio válidos.")
        if respuesta.contenido["resultado"] in ("Sin solución", "Derivado"):
            texto(respuesta.contenido, "justificacion")
        if not registro.gestiones.exclude(tipo=GestionInterna.Tipo.ASIGNACION).exists():
            raise ErrorFlujo("Registra al menos una gestión antes de enviar a revisión.")
        respuesta.situacion = Revision.PENDIENTE
        respuesta.enviada_en = timezone.now()
        respuesta.save(update_fields=["situacion", "enviada_en"])
        proyectar(registro, Etapa.APROBACION, usuario)
    elif accion in ("aprobar", "devolver"):
        detalle = texto(datos, "observaciones", accion == "devolver")
        respuesta.revisor = usuario
        respuesta.revisada_en = timezone.now()
        respuesta.observaciones = detalle
        respuesta.situacion = Revision.APROBADA if accion == "aprobar" else Revision.DEVUELTA
        respuesta.save(update_fields=["revisor", "revisada_en", "observaciones", "situacion"])
        proyectar(registro, Etapa.APROBADA if accion == "aprobar" else Etapa.GESTION, usuario)
    elif accion == "comunicar":
        medio = texto(datos, "medio")
        resultado = texto(datos, "resultado")
        if medio not in MEDIOS or resultado not in (Comunicacion.INTENTO, Comunicacion.FALLIDA, Comunicacion.EFECTIVA):
            raise ErrorFlujo("Medio o resultado de comunicación inválido.")
        if medio == "CORREO" and not registro.correo_ciudadano:
            raise ErrorFlujo("No hay un correo registrado para esta solicitud.")
        evidencia = texto(datos, "evidencia", resultado == Comunicacion.EFECTIVA or medio == "OTRO")
        publicacion = resultado == Comunicacion.EFECTIVA and datos.get("publicar") is True
        ComunicacionResolucion.objects.create(
            respuesta=respuesta, autor=usuario, medio=medio, resultado=resultado,
            destinatario=registro.correo_ciudadano if medio == "CORREO" else "",
            evidencia=evidencia, publicar=publicacion,
        )
        detalle = resultado
        if resultado == Comunicacion.EFECTIVA:
            proyectar(registro, Etapa.RESPONDIDO, usuario)
        if publicacion and registro.correo_verificado and registro.correo_ciudadano and not respuesta.comunicaciones.filter(
            medio="CORREO", resultado__in=(Comunicacion.PENDIENTE, Comunicacion.EN_ENVIO, Comunicacion.ACEPTADA),
        ).exists():
            programar_correo(usuario, registro, respuesta)
    elif accion == "correo":
        if respuesta.comunicaciones.filter(medio="CORREO", resultado__in=(
            Comunicacion.PENDIENTE, Comunicacion.EN_ENVIO, Comunicacion.ACEPTADA, Comunicacion.EFECTIVA,
        )).exists():
            return 409
        programar_correo(usuario, registro, respuesta)
    elif accion == "cerrar":
        if respuesta is None or respuesta.situacion != Revision.APROBADA or not respuesta.revisor_id or respuesta.revisor_id == respuesta.autor_id or not respuesta.comunicaciones.filter(
            resultado=Comunicacion.EFECTIVA,
        ).exclude(evidencia="").exists():
            return 409
        proyectar(registro, Etapa.CERRADO, usuario)
        if registro.correo_ciudadano and registro.correo_verificado:
            programar_correo(usuario, registro, respuesta, cierre=True)
    elif accion == "reabrir":
        detalle = texto(datos, "motivo")
        if not registro.etapa:
            detalle += " · Reapertura de resolución histórica."
        if registro.resuelto_en:
            detalle += f" · Fecha anterior registrada: {registro.resuelto_en.isoformat()}."
        if registro.responsable_gestion_id and not encargado_habilitado(registro.responsable_gestion, registro):
            registro.responsable_gestion = None
            registro.save(update_fields=["responsable_gestion"])
        proyectar(registro, Etapa.GESTION if registro.responsable_gestion_id else Etapa.REVISION, usuario)
    elif accion == "reasignar":
        motivo = texto(datos, "motivo")
        destino = datos.get("destino")
        if not isinstance(destino, str) or not destino.isascii() or not destino.isdecimal() or len(destino) > 18:
            raise ErrorFlujo("Selecciona un establecimiento de destino válido.")
        nuevo = Establecimiento.objects.filter(pk=int(destino), activo=True).first()
        if nuevo is None or nuevo.pk == registro.establecimiento_id:
            raise ErrorFlujo("Selecciona otro establecimiento activo.")
        detalle = f"{registro.establecimiento.nombre} → {nuevo.nombre}. Motivo: {motivo}"
        registro.establecimiento = nuevo
        if registro.responsable_gestion_id and not encargado_habilitado(registro.responsable_gestion, registro):
            registro.responsable_gestion = None
            detalle += " Se retiró la responsabilidad anterior."
        registro.save(update_fields=["establecimiento", "responsable_gestion"])
        # La causa registrada impide reutilizar una aprobación de la sede anterior.
        proyectar(registro, Etapa.REVISION, usuario)

    evento = registrar_evento(registro, usuario, accion, respuesta, detalle)
    if accion == "enviar_revision":
        if not alertar(evento, Alerta.REVISION, lambda u: u.pk != respuesta.autor_id and puede_revisar(u, registro)):
            alertar(evento, Alerta.SIN_REVISOR, lambda u: u.is_superuser or COORDINACION_DSM in grupos_oirs(u))
    elif accion in ("aprobar", "devolver", "reabrir"):
        tipo = {"aprobar": Alerta.APROBADA, "devolver": Alerta.DEVUELTA, "reabrir": Alerta.REAPERTURA}[accion]
        alertar(evento, tipo, lambda u: u.pk == registro.responsable_gestion_id)
    elif accion == "reasignar":
        alertar(evento, Alerta.REASIGNACION, lambda u: encargado_habilitado(u, registro))
    elif accion == "comunicar" and detalle == Comunicacion.FALLIDA:
        alertar(evento, Alerta.FALLO_COMUNICACION, lambda u: u.pk == registro.responsable_gestion_id)
    return 201
