ADMINISTRADOR = "OIRS · Administrador del sistema"
COORDINACION_DSM = "OIRS · Coordinador OIRS DSM"
COORDINACION_ESTABLECIMIENTO = "OIRS · Coordinador OIRS de establecimiento"
DIRECCION_ESTABLECIMIENTO = "OIRS · Director de establecimiento"

PERMISOS_POR_ROL = {
    ADMINISTRADOR: ("view_requerimiento", "change_requerimiento"),
    COORDINACION_DSM: ("view_requerimiento",),
    COORDINACION_ESTABLECIMIENTO: ("view_requerimiento",),
    DIRECCION_ESTABLECIMIENTO: ("view_requerimiento",),
}
ROLES_ESTABLECIMIENTO = {COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO}


def grupos_oirs(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    return set(user.groups.filter(name__in=PERMISOS_POR_ROL).values_list("name", flat=True))


def permiso_oirs(user, permiso, grupos=None):
    if permiso == "view_requerimiento":
        return alcance_requerimientos(user, grupos) != ()
    if not user.is_authenticated or not user.is_active:
        return False
    if grupos is None:
        grupos = grupos_oirs(user)
    if grupos & ROLES_ESTABLECIMIENTO:
        return False
    habilitado = user.is_superuser or any(permiso in PERMISOS_POR_ROL[rol] for rol in grupos)
    return habilitado and user.has_perm(f"gestion.{permiso}")


def alcance_requerimientos(user, grupos=None):
    """Devuelve None para acceso global, o una tupla de IDs autorizados."""
    if not user.is_authenticated or not user.is_active or not user.has_perm("gestion.view_requerimiento"):
        return ()
    if user.is_superuser:
        return None
    if grupos is None:
        grupos = grupos_oirs(user)
    if grupos & ROLES_ESTABLECIMIENTO:
        return establecimientos_asignados(user)
    if grupos & {ADMINISTRADOR, COORDINACION_DSM}:
        return None
    return ()


def establecimientos_asignados(user):
    return tuple(AsignacionEstablecimiento.objects.filter(
        usuario_id=user.pk, establecimiento__activo=True,
    ).values_list("establecimiento_id", flat=True))


def puede_coordinar_globalmente(user, grupos=None):
    return alcance_requerimientos(user, grupos) is None and (
        user.is_superuser or COORDINACION_DSM in (grupos if grupos is not None else grupos_oirs(user))
    )


def aplicar_alcance(registros, alcance):
    return registros if alcance is None else registros.filter(establecimiento_id__in=alcance)


def roles_visibles(user, grupos):
    if not user.is_authenticated:
        return ["Ciudadano sin autenticación"]
    if user.is_active and user.is_superuser:
        grupos = grupos | {ADMINISTRADOR}
    return [nombre.removeprefix("OIRS · ") for nombre in PERMISOS_POR_ROL if nombre in grupos] or [
        "Cuenta sin rol OIRS asignado",
    ]
from .models import AsignacionEstablecimiento


