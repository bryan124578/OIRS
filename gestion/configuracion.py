from django.contrib.admin.models import ADDITION, CHANGE, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.forms import DateInput, ModelForm, modelform_factory
from django.http import HttpResponseForbidden, HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import CategoriaSolicitud, Establecimiento, Feriado, PoliticaPlazo, SubcategoriaSolicitud
from .roles import ADMINISTRADOR, alcance_requerimientos, grupos_oirs


CATALOGOS = {
    "establecimientos": (Establecimiento, ("nombre", "activo"), "Establecimientos"),
    "feriados": (Feriado, ("nombre", "fecha"), "Feriados"),
    "categorias": (CategoriaSolicitud, ("nombre", "activa"), "Categorías"),
    "subcategorias": (SubcategoriaSolicitud, ("categoria", "nombre", "activa"), "Subcategorías"),
}


def administrar_catalogo(usuario, modelo, accion):
    grupos = grupos_oirs(usuario)
    return (alcance_requerimientos(usuario, grupos) is None
            and (usuario.is_superuser or ADMINISTRADOR in grupos)
            and usuario.has_perm(f"gestion.{accion}_{modelo._meta.model_name}"))


class PoliticaPlazoForm(ModelForm):
    class Meta:
        model = PoliticaPlazo
        fields = ("dias_habiles", "umbral", "motivo")
        labels = {"dias_habiles": "Plazo en días hábiles", "umbral": "Aviso con días hábiles restantes"}

    def clean(self):
        datos = super().clean()
        dias, umbral = datos.get("dias_habiles"), datos.get("umbral")
        if dias is not None and umbral is not None and umbral > dias:
            self.add_error("umbral", "El umbral no puede superar el plazo de respuesta.")
        return datos


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def politicas(request):
    if not administrar_catalogo(request.user, PoliticaPlazo, "view"):
        return HttpResponseForbidden()
    puede_agregar = administrar_catalogo(request.user, PoliticaPlazo, "add")
    if request.method == "POST" and not puede_agregar:
        return HttpResponseForbidden()
    form = PoliticaPlazoForm(request.POST if request.method == "POST" else None) if puede_agregar else None
    if request.method == "POST" and form.is_valid():
        politica = form.save(commit=False)
        politica.autor = request.user
        politica.save()
        LogEntry.objects.create(
            user=request.user, content_type=ContentType.objects.get_for_model(PoliticaPlazo),
            object_id=str(politica.pk), object_repr="Política de plazo", action_flag=ADDITION,
            change_message=f"OIRS · Plazo {politica.dias_habiles}, umbral {politica.umbral}.",
        )
        return redirect("politicas_oirs")
    return render(request, "politicas_oirs.html", {"formulario": form, "politicas": PoliticaPlazo.objects.all()})


@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def catalogo(request, tipo, pk=None):
    if tipo not in CATALOGOS:
        return HttpResponseNotFound()
    modelo, campos, titulo = CATALOGOS[tipo]
    puede_ver = administrar_catalogo(request.user, modelo, "view")
    puede_agregar = administrar_catalogo(request.user, modelo, "add")
    puede_editar = administrar_catalogo(request.user, modelo, "change")
    if not puede_ver or (pk is not None and not puede_editar) or (request.method == "POST" and pk is None and not puede_agregar):
        return HttpResponseForbidden("No tienes autorización para administrar este catálogo.")
    objeto = None
    if pk is not None:
        if not 0 < pk < 2**63:
            return HttpResponseNotFound()
        registros = modelo.objects.select_for_update() if request.method == "POST" else modelo.objects
        objeto = get_object_or_404(registros, pk=pk)
    formulario = None
    if puede_agregar or objeto is not None:
        clase = modelform_factory(modelo, fields=campos, widgets={"fecha": DateInput(attrs={"type": "date"}, format="%Y-%m-%d")})
        formulario = clase(request.POST if request.method == "POST" else None, instance=objeto)
    protegido = modelo is Establecimiento and objeto and objeto.nombre == "Otro / No corresponde"
    valido = request.method == "POST" and formulario.is_valid()
    if valido and protegido and formulario.has_changed():
        formulario.add_error(None, "La sede de derivación municipal se conserva como referencia del flujo institucional.")
        valido = False
    if valido and modelo is SubcategoriaSolicitud and pk is not None and "categoria" in formulario.changed_data:
        formulario.add_error("categoria", "La relación original se conserva. Crea otra subcategoría para la nueva categoría.")
        valido = False
    if valido and modelo is Feriado and "fecha" in formulario.changed_data and request.POST.get("confirmar_recalculo") != "on":
        formulario.add_error(None, "Confirma el efecto de modificar el calendario de días hábiles.")
        valido = False
    if valido:
        registro = formulario.save()
        LogEntry.objects.create(
            user=request.user,
            content_type=ContentType.objects.get_for_model(modelo),
            object_id=str(registro.pk),
            object_repr=str(registro)[:200],
            action_flag=CHANGE if pk is not None else ADDITION,
            change_message="OIRS · Campos modificados: " + ", ".join(formulario.changed_data)
                           + (". Recalculo de calendario confirmado." if modelo is Feriado and "fecha" in formulario.changed_data else ""),
        )
        return redirect("catalogo_oirs", tipo=tipo)
    return render(request, "catalogo_oirs.html", {
        "registros": modelo.objects.all(), "formulario": formulario, "tipo": tipo,
        "titulo": titulo, "objeto": objeto, "puede_editar": puede_editar,
    })
