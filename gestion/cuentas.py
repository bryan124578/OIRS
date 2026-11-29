from django import forms
from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.debug import sensitive_post_parameters

from .models import AsignacionEstablecimiento, AvisoCorreoInterno, Establecimiento, EventoResolucion, GestionInterna, HistorialRequerimiento
from .roles import ADMINISTRADOR, PERMISOS_POR_ROL, ROLES_ESTABLECIMIENTO, alcance_requerimientos


Usuario = get_user_model()
ROLES_DELEGABLES = set(PERMISOS_POR_ROL) - {ADMINISTRADOR}


def puede_administrar_cuentas(usuario):
    return usuario.is_superuser and alcance_requerimientos(usuario) is None


class CuentaForm(forms.ModelForm):
    rol = forms.ModelChoiceField(queryset=Group.objects.filter(name__in=ROLES_DELEGABLES),
                                 help_text="Para tramitar casos de un CESFAM, elige Coordinador OIRS de establecimiento.")
    sedes = forms.ModelMultipleChoiceField(queryset=Establecimiento.objects.filter(activo=True), required=False,
                                          widget=forms.CheckboxSelectMultiple)
    clave = forms.CharField(label="Nueva contraseña", widget=forms.PasswordInput, strip=False, required=False, max_length=256)
    confirmar = forms.CharField(label="Repetir contraseña", widget=forms.PasswordInput, strip=False, required=False, max_length=256)

    class Meta:
        model = Usuario
        fields = ("username", "first_name", "last_name", "email", "is_active")

    def clean(self):
        datos = super().clean()
        rol, sedes = datos.get("rol"), datos.get("sedes")
        if rol is not None and set(rol.permissions.values_list("content_type__app_label", "codename")) != {
            ("gestion", permiso) for permiso in PERMISOS_POR_ROL[rol.name]
        }:
            self.add_error("rol", "Los permisos del grupo no coinciden con la matriz OIRS.")
        if rol is not None and sedes is not None and (rol.name in ROLES_ESTABLECIMIENTO) != bool(sedes):
            self.add_error("sedes", "Los roles de establecimiento requieren al menos una sede activa. El rol DSM usa alcance global.")
        clave = datos.get("clave")
        if clave != datos.get("confirmar"):
            self.add_error("confirmar", "Las contraseñas no coinciden.")
        if not self.instance.pk and not clave:
            self.add_error("clave", "Establece una contraseña para la cuenta nueva.")
        if clave:
            candidato = Usuario(**{campo: datos.get(campo, "") for campo in ("username", "first_name", "last_name")})
            try:
                validate_password(clave, candidato)
            except ValidationError as error:
                self.add_error("clave", error)
        return datos


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_post_parameters("clave", "confirmar")
@transaction.atomic
def cuentas(request, pk=None):
    if not puede_administrar_cuentas(request.user):
        return HttpResponseForbidden()
    gestionables = Usuario.objects.filter(is_staff=False, is_superuser=False, user_permissions__isnull=True).exclude(
        groups__in=Group.objects.exclude(name__in=ROLES_DELEGABLES)
    )
    cuenta = None
    inicial = {}
    if pk is not None:
        if not 0 < pk < 2**63:
            raise Http404
        registros = Usuario.objects.select_for_update().filter(pk__in=gestionables) if request.method == "POST" else gestionables
        cuenta = get_object_or_404(registros, pk=pk)
        roles = list(cuenta.groups.all())
        inicial = {"rol": roles[0] if len(roles) == 1 else None,
                   "sedes": AsignacionEstablecimiento.objects.filter(usuario=cuenta).values_list("establecimiento_id", flat=True)}
    form = CuentaForm(request.POST if request.method == "POST" else None, instance=cuenta, initial=inicial)
    if request.method == "POST" and form.is_valid():
        usuario = form.save(commit=False)
        datos = form.cleaned_data
        if datos["clave"]:
            usuario.set_password(datos["clave"])
        usuario.save()
        usuario.groups.set([datos["rol"]])
        destinos = {sede.pk for sede in datos["sedes"]}
        asignaciones = AsignacionEstablecimiento.objects.filter(usuario=usuario)
        actuales = set(asignaciones.values_list("establecimiento_id", flat=True))
        asignaciones.exclude(establecimiento_id__in=destinos).delete()
        AsignacionEstablecimiento.objects.bulk_create([
            AsignacionEstablecimiento(usuario=usuario, establecimiento_id=sede) for sede in destinos - actuales
        ])
        LogEntry.objects.create(user=request.user, content_type=ContentType.objects.get_for_model(Usuario),
                                object_id=str(usuario.pk), object_repr=usuario.get_username(),
                                action_flag=CHANGE if pk else ADDITION,
                                change_message=f"OIRS · Campos: {', '.join(form.changed_data)}. Rol: {datos['rol'].name}. "
                                               f"Estado activo: {usuario.is_active}. Sedes: {', '.join(map(str, sorted(destinos)))}.")
        return redirect("cuentas_oirs")
    return render(request, "cuentas_oirs.html", {"form": form, "registros": gestionables.order_by("username").distinct(), "cuenta": cuenta})


@never_cache
@require_http_methods(["GET"])
def auditoria(request):
    if not puede_administrar_cuentas(request.user):
        return HttpResponseForbidden()
    entradas = []
    fuentes = (
        (LogEntry.objects.order_by("-action_time", "-pk"), "action_time", "user__username", "change_message", "object_id", "Administración"),
        (EventoResolucion.objects.order_by("-fecha", "-pk"), "fecha", "autor__username", "accion", "requerimiento_id", "Resolución"),
        (GestionInterna.objects.order_by("-fecha", "-pk"), "fecha", "autor__username", "tipo", "requerimiento_id", "Gestión"),
        (HistorialRequerimiento.objects.order_by("-fecha", "-pk"), "fecha", "responsable__username", "accion", "requerimiento_id", "Expediente"),
        (AvisoCorreoInterno.objects.filter(procesado_en__isnull=False).order_by("-procesado_en", "-pk"),
         "procesado_en", "notificacion__destinatario__username", "estado", "notificacion__requerimiento_id", "Aviso por correo"),
    )
    for registros, fecha, actor, accion, objeto, fuente in fuentes:
        entradas.extend((f, fuente, u, a, o) for f, u, a, o in registros.values_list(fecha, actor, accion, objeto)[:100])
    entradas.sort(key=lambda fila: fila[0], reverse=True)
    return render(request, "auditoria_oirs.html", {"entradas": entradas[:100]})
