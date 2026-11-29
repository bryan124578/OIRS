from django.contrib.auth import get_user_model
from django.conf import settings
from django.db.models import Q

from .models import AvisoCorreoInterno, NotificacionInterna
from .roles import PERMISOS_POR_ROL, alcance_requerimientos


TIPOS_CON_CORREO = {"NUEVO", "PROXIMO", "VENCIDO", "REVISION", "DEVUELTA", "APROBADA", "ASIGNACION"}


def alcances_destinatarios():
    candidatos = get_user_model().objects.filter(is_active=True).filter(
        Q(is_superuser=True) | Q(groups__name__in=PERMISOS_POR_ROL),
    ).distinct()
    return [
        (usuario.pk, alcance)
        for usuario in candidatos
        if (alcance := alcance_requerimientos(usuario)) != ()
    ]


def notificar_requerimiento(registro, tipo, destinatarios, *, evento=None):
    creadas = 0
    for usuario_id, alcance in destinatarios:
        if alcance is None or registro.establecimiento_id in alcance:
            fila, creada = NotificacionInterna.objects.get_or_create(
                destinatario_id=usuario_id, requerimiento_id=registro.pk, tipo=tipo, evento=evento,
            )
            if creada:
                creadas += 1
                if settings.OIRS_AVISOS_INTERNOS_CORREO and tipo in TIPOS_CON_CORREO:
                    correo = get_user_model().objects.filter(pk=usuario_id, is_active=True).values_list("email", flat=True).first()
                    if correo:
                        AvisoCorreoInterno.objects.create(notificacion=fila, destinatario=correo)
    return creadas
