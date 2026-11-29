import re

from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import AdjuntoPrivado, Requerimiento
from .operaciones import encargado_habilitado
from .roles import alcance_requerimientos, aplicar_alcance


MAX_BYTES = 2 * 1024 * 1024
FIRMAS = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}


def validar_archivo(archivo):
    nombre = archivo.name
    if len(nombre) > 150 or not re.fullmatch(r"[\w][\w .()-]*", nombre):
        raise ValueError("El nombre del archivo contiene caracteres no permitidos.")
    firma = FIRMAS.get("." + nombre.rpartition(".")[2].lower())
    contenido = archivo.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise ValueError("El archivo supera el límite de 2 MiB.")
    if not firma or not contenido.startswith(firma):
        raise ValueError("Adjunta un archivo PDF, PNG o JPEG válido.")
    return {"nombre": nombre, "contenido": contenido}


@never_cache
@require_http_methods(["GET"])
def descargar_adjunto(request, identificador):
    registros = aplicar_alcance(Requerimiento.objects, alcance_requerimientos(request.user))
    adjunto = None
    if 0 < identificador < 2**63:
        adjunto = AdjuntoPrivado.objects.filter(pk=identificador, requerimiento__in=registros).first()
    if adjunto is None:
        return JsonResponse({"error": "Archivo no disponible."}, status=404)
    respuesta = HttpResponse(bytes(adjunto.contenido), content_type="application/octet-stream")
    respuesta["Content-Disposition"] = content_disposition_header(True, adjunto.nombre)
    respuesta["X-Content-Type-Options"] = "nosniff"
    respuesta["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return respuesta


@never_cache
@require_http_methods(["POST"])
@transaction.atomic
def subir_adjunto(request, pk):
    if not 0 < pk < 2**63:
        return JsonResponse({"error": "Expediente no disponible para adjuntar."}, status=404)
    registros = aplicar_alcance(Requerimiento.objects, alcance_requerimientos(request.user))
    registro = registros.select_for_update().filter(pk=pk).first()
    if (not registro or registro.responsable_gestion_id != request.user.pk
            or registro.etapa == Requerimiento.Etapa.CERRADO or not encargado_habilitado(request.user, registro)):
        return JsonResponse({"error": "Expediente no disponible para adjuntar."}, status=404)
    archivos = request.FILES.getlist("archivo")
    origen = request.POST.get("origen", "")
    destino = request.POST.get("destino", "")
    if len(archivos) != 1 or set(request.FILES) != {"archivo"} or origen not in ("gestion", "comunicacion") or not re.fullmatch(r"[0-9]{1,18}", destino):
        return JsonResponse({"error": "Selecciona un archivo y un movimiento válido."}, status=400)
    if origen == "gestion":
        existe = registro.gestiones.filter(pk=destino).exists()
    else:
        existe = registro.respuestas.filter(comunicaciones__pk=destino).exists()
    if not existe:
        return JsonResponse({"error": "Movimiento no disponible."}, status=404)
    try:
        datos = validar_archivo(archivos[0])
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    if registro.adjuntos.count() >= 10:
        return JsonResponse({"error": "El expediente admite hasta diez adjuntos."}, status=400)
    AdjuntoPrivado.objects.create(requerimiento=registro, autor=request.user, **{f"{origen}_id": destino}, **datos)
    return JsonResponse({"message": "Adjunto guardado."}, status=201)
