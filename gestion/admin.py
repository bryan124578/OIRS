from django.contrib import admin
from django.forms import ModelForm
from .models import AsignacionEstablecimiento, EncuestaSatisfaccion, Establecimiento, Feriado, HistorialRequerimiento, Requerimiento
from .roles import alcance_requerimientos, aplicar_alcance, permiso_oirs
from .servicios import guardar_requerimiento


class AdminGlobal(admin.ModelAdmin):
    def permite_acceso(self, request):
        return alcance_requerimientos(request.user) is None

    def has_module_permission(self, request):
        return self.permite_acceso(request) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return self.permite_acceso(request) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self.permite_acceso(request) and super().has_change_permission(request, obj)

    def has_add_permission(self, request):
        return self.permite_acceso(request) and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return self.permite_acceso(request) and super().has_delete_permission(request, obj)


@admin.register(Feriado)
class FeriadoAdmin(AdminGlobal):
    list_display = ("fecha", "nombre")
    search_fields = ("nombre",)
    date_hierarchy = "fecha"


@admin.register(Establecimiento)
class EstablecimientoAdmin(AdminGlobal):
    list_display = ("nombre", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)


@admin.register(AsignacionEstablecimiento)
class AsignacionEstablecimientoAdmin(AdminGlobal):
    list_display = ("usuario", "establecimiento")
    list_filter = ("establecimiento",)
    search_fields = ("usuario__username", "establecimiento__nombre")
    list_select_related = ("usuario", "establecimiento")

    def permite_acceso(self, request):
        return request.user.is_superuser and super().permite_acceso(request)


class RequerimientoAdminForm(ModelForm):
    class Meta:
        model = Requerimiento
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            for nombre in ("nombre_ciudadano", "rut_ciudadano"):
                if nombre in self.fields and not getattr(self.instance, nombre):
                    self.fields[nombre].required = False


@admin.register(Requerimiento)
class RequerimientoAdmin(admin.ModelAdmin):
    form = RequerimientoAdminForm
    list_display = ("id", "asunto", "nombre_ciudadano", "establecimiento", "estado", "creado_en")
    list_filter = ("estado", ("establecimiento", admin.RelatedOnlyFieldListFilter))
    search_fields = ("asunto", "nombre_ciudadano", "rut_ciudadano")
    readonly_fields = (
        "establecimiento_original", "resuelto_en", "estado", "etapa", "responsable_gestion",
        "categoria_catalogo", "subcategoria_catalogo", "categoria_solicitud", "subcategoria_solicitud",
    )
    list_select_related = ("establecimiento",)

    def get_readonly_fields(self, request, obj=None):
        return (*self.readonly_fields, "establecimiento") if obj else self.readonly_fields

    def get_queryset(self, request):
        return aplicar_alcance(super().get_queryset(request), alcance_requerimientos(request.user))

    def has_module_permission(self, request):
        return self.has_view_permission(request) or self.has_add_permission(request)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.establecimiento_original = obj.establecimiento.nombre
        guardar_requerimiento(obj, responsable=request.user)

    def has_view_permission(self, request, obj=None):
        alcance = alcance_requerimientos(request.user)
        return alcance is None or bool(alcance) and (obj is None or obj.establecimiento_id in alcance)

    def has_change_permission(self, request, obj=None):
        return permiso_oirs(request.user, "change_requerimiento")

    def has_add_permission(self, request):
        return permiso_oirs(request.user, "add_requerimiento")

    def has_delete_permission(self, request, obj=None):
        return permiso_oirs(request.user, "delete_requerimiento")


@admin.register(HistorialRequerimiento)
class HistorialRequerimientoAdmin(admin.ModelAdmin):
    list_display = ("requerimiento", "accion", "estado_anterior", "estado_nuevo", "responsable", "fecha")
    list_filter = ("accion", "fecha")
    list_select_related = ("requerimiento", "responsable")
    readonly_fields = list_display

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        alcance = alcance_requerimientos(request.user)
        return queryset if alcance is None else queryset.filter(requerimiento__establecimiento_id__in=alcance)

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    def has_view_permission(self, request, obj=None):
        alcance = alcance_requerimientos(request.user)
        return alcance is None or bool(alcance) and (obj is None or obj.requerimiento.establecimiento_id in alcance)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EncuestaSatisfaccion)
class EncuestaSatisfaccionAdmin(AdminGlobal):
    list_display = ("id", "requerimiento", "puntaje", "creado_en")
    list_filter = ("puntaje",)
