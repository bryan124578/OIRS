import re
from datetime import date, datetime
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from .plazos import SANTIAGO


COLUMNAS_REQUERIMIENTOS = (
    "Folio", "Establecimiento", "Fecha de registro", "Estado",
    "Fecha límite", "Situación del plazo", "Fecha de resolución",
)
COLUMNAS_INDICADORES = ("Sección", "Indicador", "Valor")
SIN_REGISTROS = "Sin registros que coincidan con los filtros."
NOTA_PLAZOS = "Plazos y cumplimiento preliminares, pendientes de validación institucional."
AZUL = "12324A"
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def fecha_local(instante):
    return timezone.localtime(instante, SANTIAGO).replace(tzinfo=None) if instante else None


def filas_requerimientos(registros):
    return [
        (
            f"PLC-{registro.pk:04d}", registro.establecimiento.nombre,
            fecha_local(registro.creado_en), registro.estado_visible,
            date.fromisoformat(plazo["fecha_limite"]) if plazo["fecha_limite"] else None,
            plazo["etiqueta"], fecha_local(registro.resuelto_en),
        )
        for registro, plazo in registros
    ]


def porcentaje(valor):
    return f"{valor:g} %" if valor is not None else "Sin datos"


def filas_indicadores(datos):
    r, e, p = datos["requerimientos"], datos["encuestas"], datos["plazos"]
    filas = [
        ("Requerimientos", "Total de requerimientos", r["total"]),
        ("Requerimientos", "Pendientes", r["pendientes"]),
        ("Requerimientos", "En proceso", r["en_proceso"]),
        ("Requerimientos", "Resueltos", r["resueltos"]),
        ("Requerimientos", "Porcentaje de resolución", porcentaje(r["porcentaje_resolucion"] if r["total"] else None)),
        ("Satisfacción", "Encuestas respondidas", e["total"]),
        ("Satisfacción", "Satisfacción promedio (1 a 5)", e["promedio"] if e["promedio"] is not None else "Sin datos"),
        ("Plazos preliminares", "Plazo en días hábiles", p["dias_habiles"]),
        ("Plazos preliminares", "Umbral en días hábiles", p["umbral_dias_habiles"]),
        ("Plazos preliminares", "Cumplimiento preliminar", porcentaje(p["porcentaje_cumplimiento"])),
    ]
    filas.extend(("Establecimientos", fila["establecimiento"], fila["total"]) for fila in r["por_establecimiento"])
    filas.extend(("Puntajes", f"{fila['puntaje']} / 5", fila["total"]) for fila in e["por_puntaje"])
    for fila in e.get("dimensiones", ()):
        etiqueta = fila["etiqueta"]
        filas.append(("Satisfacción", f"{etiqueta} (respuestas)", fila["total"]))
        filas.append(("Satisfacción", f"{etiqueta} (promedio 1 a 5)",
                      fila["promedio"] if fila["promedio"] is not None else "Sin datos"))
    filas.extend(("Plazos preliminares", fila["etiqueta"], fila["total"]) for fila in p["por_situacion"])
    filas.extend(("Flujo institucional", fila["etiqueta"], fila["total"]) for fila in datos["flujo"])
    for campo, etiqueta in (("tipos", "Tipos"), ("categorias", "Categorías"), ("resultados", "Resultados de gestión")):
        filas.extend((etiqueta, fila["etiqueta"], fila["total"]) for fila in datos[campo])
    tiempo = datos["respuesta_promedio"]
    filas.append(("Flujo institucional", "Tiempo medio de respuesta (horas corridas)",
                  tiempo["horas"] if tiempo["horas"] is not None else "Sin datos"))
    filas.append(("Flujo institucional", "Casos con evidencia de tiempo de respuesta", tiempo["total"]))
    return filas


def metadatos(generado_en, filtros):
    return (
        f"Generado el {generado_en:%d-%m-%Y %H:%M} (America/Santiago)",
        f"Filtros aplicados: {filtros}",
        NOTA_PLAZOS,
    )


def escribir_celda(celda, valor):
    if isinstance(valor, str):
        celda.value = CONTROL.sub("", valor)
        # Excel debe almacenar todo texto como texto, incluso si empieza con «=».
        celda.data_type = "s"
    else:
        celda.value = valor
        if isinstance(valor, datetime):
            celda.number_format = "dd-mm-yyyy hh:mm"
        elif isinstance(valor, date):
            celda.number_format = "dd-mm-yyyy"


def crear_excel(titulo, columnas, filas, lineas):
    archivo = BytesIO()
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Reporte OIRS"
    libro.properties.title = titulo
    for numero, texto in enumerate((titulo, *lineas), start=1):
        hoja.merge_cells(start_row=numero, start_column=1, end_row=numero, end_column=len(columnas))
        celda = hoja.cell(numero, 1)
        escribir_celda(celda, texto)
        celda.alignment = Alignment(wrap_text=True, vertical="center")
    hoja["A1"].font = Font(size=16, bold=True, color=AZUL)
    hoja.row_dimensions[1].height = 24
    hoja.row_dimensions[3].height = 32

    for numero, nombre in enumerate(columnas, start=1):
        celda = hoja.cell(6, numero)
        escribir_celda(celda, nombre)
        celda.fill = PatternFill("solid", fgColor=AZUL)
        celda.font = Font(bold=True, color="FFFFFF")
    for numero, fila in enumerate(filas or [(SIN_REGISTROS,)], start=7):
        for indice, valor in enumerate(fila, start=1):
            escribir_celda(hoja.cell(numero, indice), valor)
    if filas:
        hoja.auto_filter.ref = f"A6:{get_column_letter(len(columnas))}{6 + len(filas)}"
    else:
        hoja.merge_cells(start_row=7, start_column=1, end_row=7, end_column=len(columnas))
    hoja.freeze_panes = "B7"
    anchos = (16, 32, 25, 20, 20, 32, 25) if len(columnas) == 7 else (25, 50, 22)
    for numero, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(numero)].width = ancho
    libro.save(archivo)
    archivo.seek(0)
    return archivo


def texto_pdf(valor):
    if isinstance(valor, datetime):
        return valor.strftime("%d-%m-%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d-%m-%Y")
    return CONTROL.sub("", str(valor)) if valor is not None else "—"


def crear_pdf(titulo, columnas, filas, lineas):
    archivo = BytesIO()
    documento = SimpleDocTemplate(
        archivo, pagesize=landscape(A4), title=titulo,
        leftMargin=28, rightMargin=28, topMargin=28, bottomMargin=32,
    )
    normal = ParagraphStyle("OIRS cuerpo", fontName="Helvetica", fontSize=9, leading=12, wordWrap="CJK")
    encabezado = ParagraphStyle("OIRS encabezado", parent=normal, fontName="Helvetica-Bold", textColor=colors.white)
    portada = ParagraphStyle("OIRS título", parent=normal, fontName="Helvetica-Bold", fontSize=17, leading=21)

    def parrafo(valor, estilo=normal):
        return Paragraph(escape(texto_pdf(valor)), estilo)

    datos = [[parrafo(columna, encabezado) for columna in columnas]]
    datos.extend([parrafo(valor) for valor in fila] for fila in filas)
    estilos = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(f"#{AZUL}")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6F9")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]
    if not filas:
        datos.append([parrafo(SIN_REGISTROS), *([""] * (len(columnas) - 1))])
        estilos.append(("SPAN", (0, 1), (-1, 1)))
    proporciones = (.09, .21, .14, .11, .11, .20, .14) if len(columnas) == 7 else (.24, .55, .21)
    tabla = LongTable(
        datos, colWidths=[documento.width * valor for valor in proporciones],
        repeatRows=1, style=TableStyle(estilos),
    )

    def pie(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 17, f"Página {doc.page}")
        canvas.restoreState()

    documento.build(
        [parrafo(titulo, portada), Spacer(1, 6), *(parrafo(linea) for linea in lineas), Spacer(1, 12), tabla],
        onFirstPage=pie, onLaterPages=pie,
    )
    archivo.seek(0)
    return archivo
