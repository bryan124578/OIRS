import re
from datetime import date

from django.db.models import Avg, Case, Count, DateTimeField, F, OuterRef, Q, Subquery, When

from .forms import DIMENSIONES_ENCUESTA, ESCALA_SATISFACCION, RegistroRequerimientoForm
from .models import EncuestaSatisfaccion, Requerimiento, RespuestaInstitucional
from .plazos import CalendarioPlazos, SituacionPlazo
from .resolucion import RESULTADOS
from .roles import aplicar_alcance


FILTROS_REQUERIMIENTOS = ("folio", "estado", "establecimiento", "situacion_plazo",
                         "desde", "hasta", "tipo", "categoria", "responsable")


def datos_indicadores(alcance, filtros=None):
    estados = Requerimiento.Estado
    registros = aplicar_alcance(Requerimiento.objects, alcance)
    if filtros:
        registros = filtrar_requerimientos(registros, filtros)
        if filtros["situacion_plazo"]:
            ids = [registro.pk for registro, _ in registros_con_plazo(registros, filtros)]
            registros = registros.filter(pk__in=ids)
    requerimientos = registros.aggregate(
        total=Count("pk"),
        pendientes=Count("pk", filter=Q(estado=estados.PENDIENTE)),
        en_proceso=Count("pk", filter=Q(estado=estados.EN_PROCESO)),
        resueltos=Count("pk", filter=Q(estado=estados.RESUELTO)),
        **{f"etapa_{codigo}": Count("pk", filter=Q(etapa=codigo)) for codigo in Requerimiento.Etapa.values},
        historicos=Count("pk", filter=Q(etapa="", estado=estados.RESUELTO)),
        sin_responsable=Count("pk", filter=Q(responsable_gestion__isnull=True) & ~Q(estado=estados.RESUELTO)),
        tiempo_respuesta=Avg(F("resuelto_en") - F("creado_en"), filter=Q(
            etapa__in=(Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO), resuelto_en__gte=F("creado_en")
        )),
        con_tiempo_respuesta=Count("pk", filter=Q(
            etapa__in=(Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO), resuelto_en__gte=F("creado_en")
        )),
    )
    establecimientos = [
        {"establecimiento": fila["establecimiento__nombre"], "total": fila["total"]}
        for fila in registros.values("establecimiento_id", "establecimiento__nombre")
        .annotate(total=Count("pk")).order_by("-total", "establecimiento__nombre")
    ]
    puntuaciones = {f"puntaje_{valor}": Count("pk", filter=Q(puntaje=valor)) for valor in ESCALA_SATISFACCION}
    respuestas = EncuestaSatisfaccion.objects
    if alcance is not None:
        respuestas = respuestas.filter(
            Q(establecimiento_id__in=alcance) |
            Q(establecimiento_id__isnull=True, requerimiento__establecimiento_id__in=alcance)
        )
    if filtros:
        if filtros["establecimiento"]:
            sede = filtros["establecimiento"]
            respuestas = respuestas.filter(Q(establecimiento__nombre=sede) |
                                            Q(establecimiento__isnull=True, requerimiento__establecimiento__nombre=sede))
        respuestas = filtrar_periodo(respuestas, filtros)
    encuestas = respuestas.aggregate(
        total=Count("pk"),
        promedio=Avg("puntaje", filter=Q(puntaje__in=ESCALA_SATISFACCION)),
        **{f"media_{campo}": Avg(campo, filter=Q(**{f"{campo}__in": ESCALA_SATISFACCION}))
           for campo in DIMENSIONES_ENCUESTA},
        **{f"total_{campo}": Count("pk", filter=Q(**{f"{campo}__in": ESCALA_SATISFACCION}))
           for campo in DIMENSIONES_ENCUESTA},
        **puntuaciones,
    )
    plazos = CalendarioPlazos.desde_base().indicadores(
        registros.order_by().values_list(
            "creado_en", "estado",
            Case(
                When(etapa__in=(Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO), then="resuelto_en"),
                output_field=DateTimeField(),
            ),
        ).iterator()
    )

    total = requerimientos["total"]
    promedio = encuestas["promedio"]
    ultima = RespuestaInstitucional.objects.filter(requerimiento_id=OuterRef("pk")).order_by("-version")
    versiones = RespuestaInstitucional.objects.filter(
        pk__in=registros.annotate(ultima=Subquery(ultima.values("pk")[:1])).values("ultima"),
    )
    devueltas = versiones.filter(situacion=RespuestaInstitucional.Situacion.DEVUELTA).count()
    resultados = versiones.filter(
        requerimiento__etapa__in=(Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO),
        contenido__resultado__in=RESULTADOS,
    ).order_by().values("contenido__resultado").annotate(total=Count("pk"))
    tiempo = requerimientos.get("tiempo_respuesta")
    distribuciones = {
        agrupacion: [{"etiqueta": fila[campo] or "Sin registro", "total": fila["total"]}
                     for fila in registros.order_by().values(campo).annotate(total=Count("pk")).order_by("-total", campo)]
        for agrupacion, campo in (("tipos", "tipo_solicitud"), ("categorias", "categoria_solicitud"))
    }
    return {
        "requerimientos": {
            **{clave: requerimientos[clave] for clave in ("total", "pendientes", "en_proceso", "resueltos")},
            "porcentaje_resolucion": round(100 * requerimientos["resueltos"] / total, 2) if total else 0,
            "por_establecimiento": establecimientos,
        },
        "encuestas": {
            "total": encuestas["total"],
            "promedio": round(promedio, 2) if promedio is not None else None,
            "por_puntaje": [
                {"puntaje": valor, "total": encuestas[f"puntaje_{valor}"]} for valor in ESCALA_SATISFACCION
            ],
            "dimensiones": [
                {"etiqueta": etiqueta, "total": encuestas.get(f"total_{campo}", 0),
                 "promedio": round(media, 2) if (media := encuestas.get(f"media_{campo}")) is not None else None}
                for campo, etiqueta in DIMENSIONES_ENCUESTA.items()
            ],
        },
        "plazos": plazos,
        "flujo": [
            {"etiqueta": etiqueta, "total": requerimientos.get(f"etapa_{codigo}", 0)}
            for codigo, etiqueta in Requerimiento.Etapa.choices
        ] + [{"etiqueta": "Resuelto histórico sin cierre formal", "total": requerimientos.get("historicos", 0)},
             {"etiqueta": "Abierto sin responsable", "total": requerimientos.get("sin_responsable", 0)},
             {"etiqueta": "Última respuesta devuelta", "total": devueltas}],
        **distribuciones,
        "resultados": [{"etiqueta": fila["contenido__resultado"], "total": fila["total"]} for fila in resultados],
        "respuesta_promedio": {"horas": round(tiempo.total_seconds() / 3600, 2) if tiempo is not None else None,
                               "total": requerimientos.get("con_tiempo_respuesta", 0)},
    }


def identificar_folio(folio):
    coincidencia = re.fullmatch(r"PLC-([0-9]{4,19})", folio)
    if coincidencia:
        identificador = int(coincidencia[1])
    else:
        identificador = 0
    if not 0 < identificador <= 2**63 - 1 or folio != f"PLC-{identificador:04d}":
        return None
    return identificador


def filtros_requerimientos(parametros):
    if set(parametros) - set(FILTROS_REQUERIMIENTOS) or any(len(valores) != 1 for _, valores in parametros.lists()):
        raise ValueError("Hay filtros desconocidos o repetidos.")
    filtros = {clave: parametros.get(clave, "") for clave in FILTROS_REQUERIMIENTOS}
    filtros["folio"] = filtros["folio"].strip().upper()
    if filtros["folio"] and identificar_folio(filtros["folio"]) is None:
        raise ValueError("Ingresa un folio válido, por ejemplo PLC-0001.")
    if filtros["estado"] and filtros["estado"] not in (*Requerimiento.Estado.values, *Requerimiento.Etapa.values):
        raise ValueError("Selecciona un estado válido.")
    if len(filtros["establecimiento"]) > 120 or "\x00" in filtros["establecimiento"]:
        raise ValueError("Selecciona un establecimiento válido.")
    if filtros["situacion_plazo"] and filtros["situacion_plazo"] not in SituacionPlazo.values:
        raise ValueError("Selecciona una situación de plazo válida.")
    if filtros["tipo"] and filtros["tipo"] not in RegistroRequerimientoForm.tipos:
        raise ValueError("Selecciona un tipo válido.")
    if len(filtros["categoria"]) > 120 or any(ord(c) < 32 for c in filtros["categoria"]):
        raise ValueError("Selecciona una categoría válida.")
    if filtros["responsable"] and filtros["responsable"] != "sin_asignar":
        if not re.fullmatch(r"[0-9]{1,19}", filtros["responsable"]) or not 0 < int(filtros["responsable"]) < 2**63:
            raise ValueError("Selecciona un responsable válido.")
    for campo in ("desde", "hasta"):
        if filtros[campo]:
            try:
                valor = date.fromisoformat(filtros[campo])
                if valor.isoformat() != filtros[campo] or not 1900 <= valor.year <= 9998:
                    raise ValueError
            except ValueError:
                raise ValueError("Ingresa fechas válidas.") from None
    if filtros["desde"] and filtros["hasta"] and filtros["desde"] > filtros["hasta"]:
        raise ValueError("La fecha inicial debe preceder o coincidir con la fecha final.")
    return filtros


def filtrar_periodo(registros, filtros):
    for campo, operador in (("desde", "gte"), ("hasta", "lte")):
        if filtros[campo]:
            registros = registros.filter(**{f"creado_en__date__{operador}": filtros[campo]})
    return registros


def filtrar_requerimientos(registros, filtros):
    if filtros["folio"]:
        registros = registros.filter(pk=identificar_folio(filtros["folio"]))
    if filtros["estado"]:
        estado = filtros["estado"]
        registros = registros.filter(etapa=estado) if estado in Requerimiento.Etapa.values else registros.filter(estado=estado)
    if filtros["establecimiento"]:
        registros = registros.filter(establecimiento__nombre=filtros["establecimiento"])
    if filtros["tipo"]:
        registros = registros.filter(tipo_solicitud=filtros["tipo"])
    if filtros["categoria"]:
        registros = registros.filter(categoria_solicitud=filtros["categoria"])
    if filtros["responsable"]:
        responsable = filtros["responsable"]
        registros = registros.filter(responsable_gestion_id=None if responsable == "sin_asignar" else int(responsable))
    return filtrar_periodo(registros, filtros)


def registros_con_plazo(visibles, filtros, *, incluir_asunto=False):
    campos = ["establecimiento__nombre", "estado", "etapa", "creado_en", "resuelto_en"]
    if incluir_asunto:
        campos.append("asunto")
    registros = filtrar_requerimientos(visibles.select_related("establecimiento").only(*campos), filtros)
    calendario = CalendarioPlazos.desde_base()
    situacion = filtros["situacion_plazo"]
    for registro in registros:
        plazo = calendario.resumen(registro)
        if not situacion or plazo["codigo"] == situacion:
            yield registro, plazo


def describir_filtros(filtros, visibles, alcance):
    seleccion = []
    if filtros["folio"]:
        seleccion.append(f"Folio {filtros['folio']}")
    if filtros["estado"]:
        etiquetas = dict((*Requerimiento.Estado.choices, *Requerimiento.Etapa.choices))
        seleccion.append(f"Estado {etiquetas[filtros['estado']]}")
    if filtros["establecimiento"]:
        nombre = filtros["establecimiento"]
        if visibles.filter(establecimiento__nombre=nombre).exists():
            seleccion.append(f"Establecimiento {nombre}")
        else:
            seleccion.append("Establecimiento solicitado sin registros en el alcance")
    if filtros["situacion_plazo"]:
        seleccion.append(f"Situación del plazo {SituacionPlazo(filtros['situacion_plazo']).label}")
    for campo, etiqueta in (("desde", "Desde"), ("hasta", "Hasta"), ("tipo", "Tipo"), ("categoria", "Categoría")):
        if filtros[campo]:
            seleccion.append(f"{etiqueta} {filtros[campo]}")
    if filtros["responsable"]:
        seleccion.append("Sin responsable" if filtros["responsable"] == "sin_asignar" else "Responsable seleccionado")
    if not seleccion:
        seleccion.append("Ninguno")
    seleccion.append("Alcance global" if alcance is None else "Establecimientos asignados")
    return " · ".join(seleccion)
