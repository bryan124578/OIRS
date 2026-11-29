from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path, reverse_lazy
from . import adjuntos, configuracion, cuentas, verificacion_correo, views

auth_patterns = [
    path("acceso/", LoginView.as_view(template_name="acceso.html", next_page=reverse_lazy("inicio")), name="acceso"),
    path("salir/", LogoutView.as_view(next_page=reverse_lazy("inicio")), name="salir"),
]

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("api/correo/verificar/", verificacion_correo.solicitar_codigo, name="solicitar_codigo_correo"),
    path("cuentas/", cuentas.cuentas, name="cuentas_oirs"),
    path("cuentas/<int:pk>/", cuentas.cuentas, name="editar_cuenta_oirs"),
    path("auditoria/", cuentas.auditoria, name="auditoria_oirs"),
    path("plazos/configuracion/", configuracion.politicas, name="politicas_oirs"),
    path("configuracion/<str:tipo>/", configuracion.catalogo, name="catalogo_oirs"),
    path("configuracion/<str:tipo>/<int:pk>/", configuracion.catalogo, name="editar_catalogo_oirs"),
    path("", include((auth_patterns, "oirs_auth"))),
    path("api/indicadores/", views.api_indicadores, name="api_indicadores"),
    path("reportes/<str:reporte>/<str:formato>/", views.descargar_reporte, name="descargar_reporte"),
    path("api/notificaciones/", views.api_notificaciones, name="api_notificaciones"),
    path("api/notificaciones/<int:identificador>/leer/", views.api_notificacion_leida, name="api_notificacion_leida"),
    path("api/requerimientos/", views.api_requerimientos, name="api_requerimientos"),
    path("api/requerimientos/presencial/", views.api_requerimientos, {"presencial": True}, name="api_registro_presencial"),
    path("api/requerimientos/seguimiento/", views.api_seguimiento_requerimiento, name="api_seguimiento"),
    path("api/requerimientos/<str:folio>/detalle/", views.api_detalle_requerimiento, name="api_detalle_requerimiento"),
    path("api/requerimientos/<int:req_id>/estado/", views.api_cambiar_estado, name="api_cambiar_estado"),
    path("api/requerimientos/<int:pk>/operaciones/<str:operacion>/", views.api_operar_requerimiento, name="api_operar_requerimiento"),
    path("api/requerimientos/<int:pk>/resolucion/", views.api_resolucion, name="api_resolucion"),
    path("api/encuestas/", views.api_encuestas, name="api_encuestas"),
    path("api/adjuntos/<int:identificador>/", adjuntos.descargar_adjunto, name="descargar_adjunto"),
    path("api/requerimientos/<int:pk>/adjuntos/", adjuntos.subir_adjunto, name="subir_adjunto"),
]
