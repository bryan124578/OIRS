import json
from django.db import InterfaceError, OperationalError, transaction
from .adjuntos import validar_archivo
from django.http import FileResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods
from .consultas import (
    FILTROS_REQUERIMIENTOS, datos_indicadores, describir_filtros,
    filtros_requerimientos, identificar_folio, registros_con_plazo,
)
from .forms import DIMENSIONES_ENCUESTA, ESCALA_SATISFACCION, EncuestaSatisfaccionForm, RegistroRequerimientoForm
from .models import AdjuntoPrivado, CategoriaSolicitud, EncuestaSatisfaccion, Establecimiento, GestionInterna, HistorialRequerimiento, NotificacionInterna, Requerimiento, SubcategoriaSolicitud
from .operaciones import candidatos_responsables, encargado_habilitado, operar_requerimiento, puede_delegar, puede_operar
from .plazos import CalendarioPlazos, SituacionPlazo
from .reportes import (
    COLUMNAS_INDICADORES, COLUMNAS_REQUERIMIENTOS, crear_excel, crear_pdf,
    fecha_local, filas_indicadores, filas_requerimientos, metadatos,
)
from .roles import ADMINISTRADOR, COORDINACION_DSM, COORDINACION_ESTABLECIMIENTO, alcance_requerimientos, aplicar_alcance, grupos_oirs, permiso_oirs, roles_visibles
from .seguridad import demasiadas_solicitudes, supera_limite
from .seguimiento import emitir_codigo, huella_codigo
from .resolucion import CAMPOS, MEDIOS, RESULTADOS, ErrorFlujo, acciones_disponibles, ejecutar, orientacion_resolucion
from .models import ComunicacionResolucion
from .servicios import cambiar_estado_requerimiento, guardar_requerimiento
from .verificacion_correo import enviar_privado, verificar_codigo


def acceso_denegado(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Debes iniciar sesión."}, status=401)
    return JsonResponse({"error": "No tienes permiso para realizar esta operación."}, status=403)


def notificaciones_visibles(usuario, alcance):
    visibles = NotificacionInterna.objects.filter(destinatario=usuario)
    return visibles if alcance is None else visibles.filter(requerimiento__establecimiento_id__in=alcance)


@never_cache
@require_http_methods(["GET"])
def api_notificaciones(request):
    alcance = alcance_requerimientos(request.user)
    if alcance == ():
        return acceso_denegado(request)
    visibles = notificaciones_visibles(request.user, alcance)
    if request.GET.get("resumen") == "1":
        return JsonResponse({"no_leidas": visibles.filter(leida_en__isnull=True).count()})

    items = []
    for item in visibles.values("pk", "requerimiento_id", "tipo", "creado_en", "leida_en"):
        folio = f"PLC-{item['requerimiento_id']:04d}"
        items.append({
            "folio": folio,
            "tipo": item["tipo"],
            "etiqueta": NotificacionInterna.Tipo(item["tipo"]).label,
            "creado_en": item["creado_en"].isoformat(),
            "leida": item["leida_en"] is not None,
            "detalle_url": reverse("api_detalle_requerimiento", args=[folio]),
            "lectura_url": reverse("api_notificacion_leida", args=[item["pk"]]),
        })
    return JsonResponse({"no_leidas": sum(not item["leida"] for item in items), "notificaciones": items})


@never_cache
@require_http_methods(["POST"])
def api_notificacion_leida(request, identificador):
    alcance = alcance_requerimientos(request.user)
    if alcance == ():
        return acceso_denegado(request)
    if 0 < identificador <= 2**63 - 1:
        visible = notificaciones_visibles(request.user, alcance).filter(pk=identificador)
        if visible.filter(leida_en__isnull=True).update(leida_en=timezone.now()) or visible.exists():
            return JsonResponse({"leida": True})
    return JsonResponse({"error": "No se encontró la notificación."}, status=404)


@never_cache
def inicio(request):
    grupos = grupos_oirs(request.user)
    alcance = alcance_requerimientos(request.user, grupos)
    visibles = aplicar_alcance(Requerimiento.objects, alcance)
    return render(request, "prototipo.html", {
        "roles_oirs": roles_visibles(request.user, grupos),
        "escala_satisfaccion": ESCALA_SATISFACCION,
        "dimensiones_encuesta": DIMENSIONES_ENCUESTA,
        "situaciones_plazo": SituacionPlazo.choices,
        "establecimientos_activos": Establecimiento.objects.filter(activo=True),
        "etapas": Requerimiento.Etapa.choices,
        "estados_agrupados": Requerimiento.Estado.choices,
        "tipos_solicitud": RegistroRequerimientoForm.tipos,
        "catalogo_categorias": CategoriaSolicitud.objects.filter(activa=True),
        "catalogo_subcategorias": SubcategoriaSolicitud.objects.filter(activa=True, categoria__activa=True).select_related("categoria"),
        "categorias_filtro": visibles.exclude(categoria_solicitud="").order_by("categoria_solicitud").values_list("categoria_solicitud", flat=True).distinct() if alcance != () else (),
        "sedes_filtro": visibles.order_by("establecimiento__nombre").values_list("establecimiento__nombre", flat=True).distinct() if alcance != () else (),
        "responsables_filtro": visibles.filter(responsable_gestion__isnull=False).order_by("responsable_gestion__username").values_list("responsable_gestion_id", "responsable_gestion__username").distinct() if alcance != () else (),
        "puede_ver_bandeja": alcance != (),
        "alcance_por_establecimiento": bool(alcance),
        "es_admin_oirs": alcance is None and (request.user.is_superuser or ADMINISTRADOR in grupos),
        "puede_registro_presencial": (alcance is None and COORDINACION_DSM in grupos)
        or (bool(alcance) and COORDINACION_ESTABLECIMIENTO in grupos),
    })


@never_cache
@require_http_methods(["GET"])
def api_indicadores(request):
    try:
        alcance = alcance_requerimientos(request.user)
        if alcance == ():
            return acceso_denegado(request)
        datos = datos_indicadores(alcance, filtros_requerimientos(request.GET)) if request.GET else datos_indicadores(alcance)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except (OperationalError, InterfaceError):
        return JsonResponse({"error": "No se pudieron consultar los indicadores. Intenta nuevamente."}, status=503)
    return JsonResponse(datos)


@never_cache
@require_http_methods(["GET"])
def descargar_reporte(request, reporte, formato):
    formatos = {
        "xlsx": (crear_excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "pdf": (crear_pdf, "application/pdf"),
    }
    try:
        alcance = alcance_requerimientos(request.user)
        if alcance == ():
            return acceso_denegado(request)
        if reporte not in ("requerimientos", "indicadores") or formato not in formatos:
            return JsonResponse({"error": "El reporte o el formato no está disponible."}, status=404)

        permitidos = FILTROS_REQUERIMIENTOS
        if set(request.GET) - set(permitidos) or any(len(values) != 1 for _, values in request.GET.lists()):
            return JsonResponse({"error": "Hay filtros desconocidos o repetidos."}, status=400)

        filtros = filtros_requerimientos(request.GET)
        visibles = aplicar_alcance(Requerimiento.objects, alcance)
        descripcion = describir_filtros(filtros, visibles, alcance)
        if reporte == "requerimientos":
            titulo, columnas = "OIRS · Reporte de requerimientos", COLUMNAS_REQUERIMIENTOS
            filas = filas_requerimientos(registros_con_plazo(visibles, filtros))
        else:
            titulo, columnas = "OIRS · Reporte de indicadores", COLUMNAS_INDICADORES
            filas = filas_indicadores(datos_indicadores(alcance, filtros) if request.GET else datos_indicadores(alcance))
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    except (OperationalError, InterfaceError):
        return JsonResponse({"error": "No se pudo consultar la información del reporte."}, status=503)

    generado = fecha_local(timezone.now())
    renderizador, tipo = formatos[formato]
    archivo = renderizador(titulo, columnas, filas, metadatos(generado, descripcion))
    return FileResponse(
        archivo, as_attachment=True, filename=f"oirs_{reporte}_{generado:%Y%m%d_%H%M}.{formato}",
        content_type=tipo,
    )


SEGUIMIENTO_LIMITE = 15
SEGUIMIENTO_VENTANA = 60


@never_cache
@require_http_methods(["POST"])
def api_seguimiento_requerimiento(request):
    if supera_limite(request, "seguimiento", SEGUIMIENTO_LIMITE, SEGUIMIENTO_VENTANA):
        return demasiadas_solicitudes(SEGUIMIENTO_VENTANA)

    folio = request.POST.get("folio", "").strip().upper()
    identificador = identificar_folio(folio)
    if identificador is None:
        return JsonResponse({"error": "Ingresa un folio válido, por ejemplo PLC-0001."}, status=400)

    huella = huella_codigo(request.POST.get("codigo", "").strip())
    registro = (
        Requerimiento.objects.filter(pk=identificador, seguimiento_hash=huella)
        .values("pk", "estado", "etapa", "creado_en", "resuelto_en")
        .first()
    ) if huella else None
    if registro is None:
        return JsonResponse({"error": "No se pudo verificar el folio y el código de seguimiento."}, status=404)

    datos = {
        "code": folio,
        "status": dict(Requerimiento.Etapa.choices).get(registro.get("etapa"))
        or dict(Requerimiento.Estado.choices).get(registro["estado"], "No disponible"),
        "createdDate": timezone.localdate(registro["creado_en"]).isoformat(),
    }
    if registro.get("etapa") in (Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO):
        comunicacion = ComunicacionResolucion.objects.filter(
            respuesta__requerimiento_id=registro["pk"], resultado=ComunicacionResolucion.Resultado.EFECTIVA,
        ).select_related("respuesta").order_by("-respuesta__version", "-pk").first()
        if comunicacion is not None and comunicacion.publicar and registro["resuelto_en"]:
            datos["respuesta"] = comunicacion.respuesta.contenido["respuesta"]
            datos["fechaRespuesta"] = timezone.localdate(registro["resuelto_en"]).isoformat()
    return JsonResponse(datos)


def resumen_requerimiento(registro):
    return {
        "code": f"PLC-{registro.pk:04d}",
        "establishment": registro.establecimiento.nombre,
        "subject": registro.asunto,
        "status": registro.estado_visible,
        "createdAt": registro.creado_en.isoformat(),
    }


@never_cache
@require_http_methods(["GET"])
def api_detalle_requerimiento(request, folio):
    alcance = alcance_requerimientos(request.user)
    if alcance == ():
        return acceso_denegado(request)
    identificador = identificar_folio(folio.strip().upper())
    if identificador is None:
        return JsonResponse({"error": "El folio no es válido."}, status=400)
    registros = aplicar_alcance(Requerimiento.objects, alcance)
    registro = registros.filter(pk=identificador).select_related("establecimiento").only(
        "establecimiento__nombre", "asunto", "estado", "etapa", "creado_en", "descripcion", "resuelto_en", "responsable_gestion",
    ).first()
    if registro is None:
        return JsonResponse({"error": "No se encontró la solicitud."}, status=404)
    movimientos = HistorialRequerimiento.objects.filter(requerimiento_id=registro.pk).select_related("responsable")
    detalle = {
        **resumen_requerimiento(registro),
        "plazo": CalendarioPlazos.desde_base().resumen(registro),
        "description": registro.descripcion,
        "categoria": registro.categoria_solicitud,
        "subcategoria": registro.subcategoria_solicitud,
        "responsableGestion": registro.responsable_gestion.get_username() if registro.responsable_gestion_id else None,
        "gestiones": [
            {"id": g.pk, "tipo": g.get_tipo_display(), "autor": g.autor.get_username(), "fecha": g.fecha.isoformat(),
             "descripcion": g.descripcion, "accion": g.accion, "resultado": g.resultado}
            for g in registro.gestiones.select_related("autor")
        ],
        "resolvedAt": registro.resuelto_en.isoformat() if registro.resuelto_en else None,
        "adjuntos": [
            {"nombre": a.nombre, "url": reverse("descargar_adjunto", args=[a.pk]),
             "origen": f"Gestión #{a.gestion_id}" if a.gestion_id else
                       f"Comunicación #{a.comunicacion_id}" if a.comunicacion_id else "Ingreso ciudadano"}
            for a in registro.adjuntos.only("nombre", "gestion_id", "comunicacion_id")
        ],
        "history": [
            {
                "action": movimiento.get_accion_display(),
                "at": movimiento.fecha.isoformat(),
                "previousStatus": movimiento.get_estado_anterior_display(),
                "status": movimiento.get_estado_nuevo_display(),
                "actor": movimiento.responsable.get_username() if movimiento.responsable else None,
            }
            for movimiento in movimientos
        ],
    }
    if (registro.responsable_gestion_id == request.user.pk and registro.etapa != Requerimiento.Etapa.CERRADO
            and encargado_habilitado(request.user, registro)):
        detalle["adjuntoUrl"] = reverse("subir_adjunto", args=[registro.pk])
    if puede_delegar(request.user, registro):
        detalle["delegacion"] = {
            "url": reverse("api_operar_requerimiento", args=[registro.pk, "delegar"]),
            "candidatos": [(u.pk, u.get_username()) for u in candidatos_responsables(registro)],
        }
    if puede_operar(request.user, registro):
        if registro.responsable_gestion_id is None:
            detalle["asumirUrl"] = reverse("api_operar_requerimiento", args=[registro.pk, "asumir"])
        elif registro.responsable_gestion_id == request.user.pk:
            detalle["gestionUrl"] = reverse("api_operar_requerimiento", args=[registro.pk, "gestionar"])
            detalle["tiposGestion"] = [
                (codigo, etiqueta) for codigo, etiqueta in GestionInterna.Tipo.choices
                if codigo != GestionInterna.Tipo.ASIGNACION
            ]
    respuesta = registro.respuestas.order_by("-version").first()
    acciones_resolucion = acciones_disponibles(request.user, registro, respuesta)
    detalle["resolucion"] = {
        "url": reverse("api_resolucion", args=[registro.pk]),
        "acciones": acciones_resolucion,
        "orientacion": orientacion_resolucion(request.user, registro, acciones_resolucion),
        "correoVerificado": registro.correo_verificado,
        "destinos": list(Establecimiento.objects.filter(activo=True).exclude(pk=registro.establecimiento_id)
                         .values_list("pk", "nombre")) if "reasignar" in acciones_resolucion else [],
        "campos": CAMPOS, "medios": MEDIOS, "resultados": RESULTADOS,
        "respuesta": respuesta.contenido if respuesta else None,
        "version": respuesta.version if respuesta else None,
        "situacion": respuesta.get_situacion_display() if respuesta else None,
        "observaciones": respuesta.observaciones if respuesta else "",
        "comunicaciones": [
            {"id": c.pk, "medio": c.medio, "resultado": c.get_resultado_display(), "fecha": c.fecha.isoformat(),
             "evidencia": c.evidencia, "publicar": c.publicar}
            for c in respuesta.comunicaciones.order_by("fecha", "pk")
        ] if respuesta else [],
        "eventos": list(registro.eventos_resolucion.values("accion", "fecha", "detalle", "autor__username", "respuesta__version")),
    }
    return JsonResponse(detalle)


@never_cache
@require_http_methods(["POST"])
def api_resolucion(request, pk):
    if alcance_requerimientos(request.user) == ():
        return acceso_denegado(request)
    if not 0 < pk <= 2**63 - 1:
        return JsonResponse({"error": "Solicitud no disponible."}, status=404)
    if request.content_type != "application/json":
        return JsonResponse({"error": "Se requiere JSON."}, status=415)
    if len(request.body) > 131_072:
        return JsonResponse({"error": "La solicitud supera el tamaño admitido."}, status=413)
    try:
        datos = json.loads(request.body)
    except (ValueError, RecursionError):
        return JsonResponse({"error": "JSON no válido."}, status=400)
    if not isinstance(datos, dict) or not isinstance(datos.get("accion"), str):
        return JsonResponse({"error": "Selecciona una acción."}, status=400)
    try:
        estado = ejecutar(request.user, pk, datos["accion"], datos)
    except ErrorFlujo as error:
        return JsonResponse({"error": str(error)}, status=400)
    mensajes = {403: "Acción no autorizada para esta etapa.", 404: "Solicitud no disponible.",
                409: "Ya hay un envío o falta evidencia para completar esta acción."}
    return JsonResponse({"error": mensajes[estado]} if estado in mensajes else {"ok": True}, status=estado)


@never_cache
@require_http_methods(["POST"])
def api_operar_requerimiento(request, pk, operacion):
    if alcance_requerimientos(request.user) == ():
        return acceso_denegado(request)
    if operacion not in ("asumir", "gestionar", "delegar") or not 0 < pk <= 2**63 - 1:
        return JsonResponse({"error": "Operación inexistente."}, status=404)
    datos = {}
    if operacion in ("gestionar", "delegar"):
        if request.content_type != "application/json":
            return JsonResponse({"error": "Se requiere JSON."}, status=415)
        if len(request.body) > 65_536:
            return JsonResponse({"error": "La gestión supera el tamaño admitido."}, status=413)
        try:
            datos = json.loads(request.body)
        except (ValueError, RecursionError):
            return JsonResponse({"error": "JSON no válido."}, status=400)
    if operacion == "delegar":
        if not isinstance(datos, dict) or set(datos) != {"destino", "motivo"} or type(datos["destino"]) is not int or not (
            0 < datos["destino"] <= 2**63 - 1 and isinstance(datos["motivo"], str) and 0 < len(datos["motivo"].strip()) <= 500
            and not any(c == "\x00" or 0xD800 <= ord(c) <= 0xDFFF for c in datos["motivo"])
        ):
            return JsonResponse({"error": "Selecciona un responsable y escribe un motivo de hasta 500 caracteres."}, status=400)
        datos["motivo"] = datos["motivo"].strip()
    if operacion == "gestionar":
        campos = {"tipo", "descripcion", "accion", "resultado"}
        if not isinstance(datos, dict) or datos.keys() != campos or not all(
            isinstance(valor, str) and 0 < len(valor.strip()) <= 2000
            and "\x00" not in valor and not any(0xD800 <= ord(c) <= 0xDFFF for c in valor)
            for valor in datos.values()
        ):
            return JsonResponse({"error": "Completa el tipo, la descripción, la acción y el resultado."}, status=400)
        datos = {campo: valor.strip() for campo, valor in datos.items()}
        if datos["tipo"] not in set(GestionInterna.Tipo.values) - {GestionInterna.Tipo.ASIGNACION}:
            return JsonResponse({"error": "Tipo de gestión no válido."}, status=400)
    estado = operar_requerimiento(request.user, pk, operacion, datos)
    mensajes = {400: "El responsable seleccionado no está habilitado para este expediente.",
                403: "Solo el responsable puede registrar gestiones.", 404: "Operación no disponible.",
                409: "Otro funcionario ya asumió la responsabilidad."}
    return JsonResponse({"error": mensajes[estado]} if estado in mensajes else {"ok": True}, status=estado)


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables("data", "codigo_seguimiento")
def api_requerimientos(request, presencial=False):
    if presencial:
        if request.method != "POST":
            return HttpResponseNotAllowed(["POST"])
        grupos = grupos_oirs(request.user)
        alcance_presencial = alcance_requerimientos(request.user, grupos)
        if not ((alcance_presencial is None and COORDINACION_DSM in grupos)
                or (alcance_presencial and COORDINACION_ESTABLECIMIENTO in grupos)):
            return acceso_denegado(request)
    if request.method == "GET":
        alcance = alcance_requerimientos(request.user)
        if alcance == ():
            return acceso_denegado(request)

        try:
            filtros = filtros_requerimientos(request.GET)
        except ValueError as error:
            return JsonResponse({"error": str(error)}, status=400)
        visibles = aplicar_alcance(Requerimiento.objects, alcance)
        establecimientos = visibles.order_by(
            "establecimiento__nombre"
        ).values_list("establecimiento__nombre", flat=True).distinct()
        items = []
        for registro, plazo in registros_con_plazo(visibles, filtros, incluir_asunto=True):
            item = resumen_requerimiento(registro)
            item["detailUrl"] = reverse("api_detalle_requerimiento", args=[item["code"]])
            item["plazo"] = plazo
            items.append(item)
        return JsonResponse({"requests": items, "establishments": list(establecimientos)})

    if request.content_type not in ("application/json", "multipart/form-data"):
        return JsonResponse({"error": "El formato de la solicitud no es compatible."}, status=415)
    adjunto = None
    try:
        if request.content_type == "multipart/form-data":
            if "datos" not in request.POST:
                return JsonResponse({"error": "El formulario debe incluir los datos de la solicitud."}, status=415)
            data = json.loads(request.POST.get("datos", ""))
            archivos = request.FILES.getlist("archivo")
            if len(archivos) != 1 or set(request.FILES) != {"archivo"}:
                return JsonResponse({"error": "Selecciona un solo archivo."}, status=400)
            try:
                adjunto = validar_archivo(archivos[0])
            except ValueError as error:
                return JsonResponse({"error": str(error)}, status=400)
        else:
            data = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):
        return JsonResponse({"error": "El contenido de la solicitud no es válido."}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({"error": "Se esperaba un objeto JSON."}, status=400)

    if "establishment" not in data and "establecimiento" in data:
        data["establishment"] = data["establecimiento"]
    form = RegistroRequerimientoForm(data)
    for field in form.fields:
        if field in data and (not isinstance(data[field], str) or any(
            0xD800 <= ord(caracter) <= 0xDFFF for caracter in data[field]
        )):
            return JsonResponse({
                "error": "Revisa los campos del formulario.",
                "fields": {field: ["Este campo debe enviarse como texto."]},
            }, status=400)
    if not form.is_valid():
        return JsonResponse({
            "error": "Revisa los campos del formulario.",
            "fields": {
                field: list(errors)
                for field, errors in form.errors.items()
            },
        }, status=400)

    correo_verificado = verificar_codigo(data.get("retoCorreo"), data.get("codigoCorreo"), form.cleaned_data["contact"])
    if ("retoCorreo" in data or "codigoCorreo" in data) and not correo_verificado:
        return JsonResponse({"error": "El código de correo es incorrecto, expiró o ya se usó. Pide otro código o registra sin envío."}, status=400)
    data = form.cleaned_data
    channel = "Atención presencial" if presencial else "Formulario web"
    if not presencial and data["channel"] == form.canales[0]:
        channel = form.canales[0]  # Compatibilidad con clientes anteriores.
    identidad = {campo: data[campo] for campo in form.campos_identidad} if data.get("medio") else None
    if presencial:
        if alcance_presencial is not None and data["establishment"].pk not in alcance_presencial:
            return JsonResponse({"error": "Establecimiento no disponible."}, status=404)
        if not identidad:
            return JsonResponse({"error": "Completa la identificación y el medio de respuesta."}, status=400)
    codigo_seguimiento, seguimiento_hash = emitir_codigo()
    categoria = data["category"]
    subcategoria = data["subcategory"]
    resultado_correo = {}
    with transaction.atomic():
        req = guardar_requerimiento(Requerimiento(
            seguimiento_hash=seguimiento_hash,
            tipo_solicitud=data["type"],
            categoria_solicitud=categoria.nombre,
            categoria_catalogo=categoria,
            subcategoria_solicitud=subcategoria.nombre if subcategoria else "",
            subcategoria_catalogo=subcategoria,
            etapa=Requerimiento.Etapa.RECIBIDO if identidad else "",
            nombre_ciudadano="",
            rut_ciudadano="",
            correo_ciudadano=data["contact"],
            correo_verificado=correo_verificado,
            establecimiento=data["establishment"],
            establecimiento_original=data["establishment"].nombre,
            asunto=f"[{data['type']}] {data['subject']}",
            descripcion=(
                f"Tipo: {data['type']} | Categoría: {categoria.nombre} | "
                f"Canal: {channel}\n\n{data['description']}"
            ),
        ), responsable=request.user if presencial else None, datos_solicitante=identidad)
        if adjunto:
            AdjuntoPrivado.objects.create(requerimiento=req, autor=request.user if presencial else None, **adjunto)
        if correo_verificado:
            resultado_correo["correoConfirmacion"] = "pendiente"

            def confirmar_por_correo():
                aceptado = enviar_privado(
                    "OIRS · Confirmación de solicitud", "correo/recepcion.txt",
                    {"folio": f"PLC-{req.pk:04d}", "codigo": codigo_seguimiento,
                     "fecha": timezone.localtime(req.creado_en).strftime("%d-%m-%Y %H:%M"),
                     "establecimiento": req.establecimiento.nombre, "estado": req.estado_visible},
                    req.correo_ciudadano,
                )
                resultado_correo["correoConfirmacion"] = "aceptado" if aceptado else "fallido"

            transaction.on_commit(confirmar_por_correo)
    code = f"PLC-{req.id:04d}"
    return JsonResponse({
        "id": req.id,
        "code": code,
        "trackingCode": codigo_seguimiento,
        "status": req.get_estado_display(),
        "createdAt": req.creado_en.isoformat(),
        **resultado_correo,
    }, status=201)


@never_cache
@require_http_methods(["POST"])
def api_cambiar_estado(request, req_id):
    if not permiso_oirs(request.user, "change_requerimiento"):
        return acceso_denegado(request)

    if request.content_type != "application/json":
        return JsonResponse({"error": "La solicitud debe enviarse en formato JSON."}, status=415)
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):
        return JsonResponse({"error": "El contenido de la solicitud no es válido."}, status=400)
    estado = data.get("status") if isinstance(data, dict) else None
    if not isinstance(estado, str) or estado not in Requerimiento.Estado.values:
        return JsonResponse({"error": "Selecciona un estado permitido."}, status=400)
    if not 0 < req_id <= 2**63 - 1 or not Requerimiento.objects.filter(pk=req_id).exists():
        return JsonResponse({"error": "No se encontró la solicitud."}, status=404)
    return JsonResponse({"error": "El estado se actualiza mediante el flujo de resolución."}, status=409)


@never_cache
@require_http_methods(["POST"])
def api_encuestas(request):
    if request.content_type != "application/json":
        return JsonResponse({"error": "La respuesta debe enviarse en formato JSON."}, status=415)
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, RecursionError):
        return JsonResponse({"error": "El contenido de la respuesta no es válido."}, status=400)
    if not isinstance(data, dict) or data.keys() - {"puntaje", "comentario", "establecimiento", *DIMENSIONES_ENCUESTA}:
        return JsonResponse({"error": "La encuesta solo admite puntajes, establecimiento y comentario opcional."}, status=400)
    if type(data.get("puntaje")) is not int or data["puntaje"] not in ESCALA_SATISFACCION:
        return JsonResponse({"error": "Selecciona un puntaje entero de 1 a 5."}, status=400)
    if not isinstance(data.get("comentario", ""), str):
        return JsonResponse({"error": "El comentario debe ser texto."}, status=400)
    if any(type(data[campo]) is not int or data[campo] not in ESCALA_SATISFACCION
           for campo in DIMENSIONES_ENCUESTA.keys() & data.keys()):
        return JsonResponse({"error": "Selecciona puntajes enteros de 1 a 5."}, status=400)
    if "establecimiento" in data and (type(data["establecimiento"]) is not int or not 0 < data["establecimiento"] < 2**63):
        return JsonResponse({"error": "Selecciona un establecimiento válido."}, status=400)
    form = EncuestaSatisfaccionForm(data)
    if not form.is_valid():
        mensaje = "Selecciona un establecimiento activo." if "establecimiento" in form.errors else "El comentario debe tener hasta 500 caracteres válidos."
        return JsonResponse({"error": mensaje}, status=400)

    EncuestaSatisfaccion.objects.create(**{campo: valor for campo, valor in form.cleaned_data.items() if valor is not None})
    return JsonResponse({"message": "Gracias. Tu respuesta se guardó correctamente."}, status=201)
