from django.conf import settings
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.template.loader import render_to_string
from django.utils import timezone

from .models import AvisoCorreoInterno
from .roles import alcance_requerimientos


def procesar_aviso(pk):
    estados = AvisoCorreoInterno.Estado
    admitidos = (estados.PENDIENTE, estados.FALLIDO)
    candidatos = AvisoCorreoInterno.objects.filter(pk=pk, estado__in=admitidos, intentos__lt=3)
    aviso = candidatos.select_related("notificacion__destinatario", "notificacion__requerimiento").first()
    if aviso is None:
        return False
    usuario = aviso.notificacion.destinatario
    registro = aviso.notificacion.requerimiento
    alcance = alcance_requerimientos(usuario)
    asignacion_revocada = aviso.notificacion.tipo == "ASIGNACION" and registro.responsable_gestion_id != usuario.pk
    if (usuario.email != aviso.destinatario or asignacion_revocada
            or (alcance is not None and registro.establecimiento_id not in alcance)):
        candidatos.update(estado=estados.CANCELADO, procesado_en=timezone.now())
        return False
    if not candidatos.filter(intentos=aviso.intentos).update(estado=estados.EN_ENVIO, intentos=aviso.intentos + 1):
        return False
    try:
        validate_email(aviso.destinatario)
        cuerpo = render_to_string("correo/aviso_interno.txt", {"evento": aviso.notificacion.get_tipo_display()})
        enviados = send_mail("OIRS · Aviso de gestión", cuerpo, settings.DEFAULT_FROM_EMAIL, [aviso.destinatario])
        resultado = estados.ACEPTADO if enviados == 1 else estados.FALLIDO
    except Exception:
        resultado = estados.FALLIDO
    AvisoCorreoInterno.objects.filter(pk=pk, estado=estados.EN_ENVIO).update(estado=resultado, procesado_en=timezone.now())
    return resultado == estados.ACEPTADO
