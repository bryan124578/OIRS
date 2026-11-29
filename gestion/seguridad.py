from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.deprecation import MiddlewareMixin


def supera_limite(request, operacion, limite, ventana):
    ip = request.META.get("REMOTE_ADDR") or "desconocida"
    clave = f"oirs:{operacion}:v1:{ip}"
    for _ in range(2):
        if cache.add(clave, 1, timeout=ventana):
            return False
        try:
            return cache.incr(clave) > limite
        except ValueError:
            # La clave puede vencer entre add e incr.
            continue
    return True


def demasiadas_solicitudes(ventana):
    respuesta = JsonResponse(
        {"error": "Realizaste demasiados intentos. Espera un minuto y vuelve a intentarlo."},
        status=429, headers={"Retry-After": str(ventana)},
    )
    add_never_cache_headers(respuesta)
    return respuesta


class ProtegerEscriturasMiddleware(MiddlewareMixin):
    operaciones = {
        "api_requerimientos": "alta",
        "api_registro_presencial": "alta",
        "subir_adjunto": "adjunto",
        "api_encuestas": "encuesta",
        "oirs_auth:acceso": "acceso",
        "admin:login": "acceso",
    }
    rutas_json = {"api_requerimientos", "api_registro_presencial", "api_encuestas", "api_cambiar_estado"}

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method != "POST":
            return None
        ruta = request.resolver_match.view_name
        operacion = self.operaciones.get(ruta)
        if operacion and supera_limite(request, operacion, settings.OIRS_LIMITE_POST_POR_MINUTO, 60):
            return demasiadas_solicitudes(60)
        if ruta in self.rutas_json and request.content_type == "application/json":
            return validar_longitud(request, 16_384)
        return None


def validar_longitud(request, limite):
    longitud = request.META.get("CONTENT_LENGTH") or "0"
    if not longitud.isascii() or not longitud.isdecimal():
        return JsonResponse({"error": "Longitud de solicitud inválida."}, status=400)
    if len(longitud.lstrip("0")) > 7 or int(longitud[-7:]) > limite:
        return JsonResponse({"error": "La solicitud supera el tamaño admitido."}, status=413)
    return None


class LimitarCargaMiddleware(MiddlewareMixin):
    rutas = {"api_requerimientos", "api_registro_presencial", "subir_adjunto"}

    def process_view(self, request, view_func, view_args, view_kwargs):
        if (request.method == "POST" and request.content_type == "multipart/form-data"
                and request.resolver_match.view_name in self.rutas):
            return validar_longitud(request, 3 * 1024 * 1024)
        return None
