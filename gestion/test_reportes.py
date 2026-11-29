from datetime import datetime
from io import BytesIO, StringIO
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openpyxl import load_workbook
from pypdf import PdfReader

from .models import AsignacionEstablecimiento, EncuestaSatisfaccion, Establecimiento, Requerimiento
from .reportes import COLUMNAS_REQUERIMIENTOS, crear_excel, crear_pdf
from .roles import ADMINISTRADOR, COORDINACION_ESTABLECIMIENTO


class ReportesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_roles_oirs", stdout=StringIO())
        cls.a = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        cls.b = Establecimiento.objects.get(nombre="CESFAM Padre Las Casas")
        cls.local = get_user_model().objects.create_user(username="prueba_exportacion")
        cls.local.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO), Group.objects.get(name=ADMINISTRADOR))
        AsignacionEstablecimiento.objects.create(usuario=cls.local, establecimiento=cls.a)
        cls.sin_asignacion = get_user_model().objects.create_user(username="prueba_sin_alcance")
        cls.sin_asignacion.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO))
        fecha = datetime.fromisoformat("2026-11-20T12:00:00-03:00")
        with patch("django.utils.timezone.now", return_value=fecha):
            cls.propio = Requerimiento.objects.create(
                establecimiento=cls.a, establecimiento_original=cls.a.nombre,
                nombre_ciudadano="Ciudadano ficticio privado", rut_ciudadano="RUT-PRIVADO",
                correo_ciudadano="privado@example.test", asunto="Asunto privado",
                descripcion="Descripción privada", estado="RESUELTO", etapa="RESPONDIDO", resuelto_en=fecha,
            )
            cls.ajeno = Requerimiento.objects.create(establecimiento=cls.b, asunto="Caso ajeno")
        EncuestaSatisfaccion.objects.create(requerimiento=cls.propio, puntaje=4, comentario="Comentario privado")
        EncuestaSatisfaccion.objects.create(puntaje=5, comentario="Respuesta global privada")

    def ruta(self, reporte, formato):
        return reverse("descargar_reporte", args=[reporte, formato])

    def archivo(self, reporte, formato, filtros=None):
        response = self.client.get(self.ruta(reporte, formato), filtros or {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn(f".{formato}", response.headers["Content-Disposition"])
        self.assertIn("attachment;", response.headers["Content-Disposition"])
        return BytesIO(b"".join(response.streaming_content))

    def filtros(self):
        return {
            "folio": f" plc-{self.propio.pk:04d} ", "estado": "RESUELTO",
            "establecimiento": self.a.nombre, "situacion_plazo": "RESUELTO_DENTRO",
        }

    def test_excel_sigue_filtros_y_exporta_solo_las_siete_columnas(self):
        self.client.force_login(self.local)
        libro = load_workbook(self.archivo("requerimientos", "xlsx", self.filtros()))
        hoja = libro.active
        self.assertEqual([celda.value for celda in hoja[6]], list(COLUMNAS_REQUERIMIENTOS))
        self.assertEqual(hoja.max_row, 7)
        self.assertEqual(hoja["A7"].value, f"PLC-{self.propio.pk:04d}")
        self.assertEqual(hoja["C7"].value, datetime(2026, 11, 20, 12))
        self.assertEqual(hoja["G7"].value, datetime(2026, 11, 20, 12))
        self.assertIn("Resuelto dentro del plazo", hoja["A3"].value)
        self.assertIn("America/Santiago", hoja["A2"].value)
        libro.close()

    def test_pdf_requerimientos_omite_datos_personales_y_el_folio_ajeno(self):
        self.client.force_login(self.local)
        lector = PdfReader(self.archivo("requerimientos", "pdf", self.filtros()))
        texto = "\n".join(pagina.extract_text() for pagina in lector.pages)
        self.assertIn(f"PLC-{self.propio.pk:04d}", texto)
        self.assertIn("Fecha de resolución", texto)
        self.assertIn("Filtros aplicados", texto)
        for valor in ("privado@example.test", "RUT-PRIVADO", "Ciudadano ficticio", "Asunto privado",
                      "Descripción privada", f"PLC-{self.ajeno.pk:04d}"):
            self.assertNotIn(valor, texto)

    def test_indicadores_en_ambos_formatos_reutilizan_el_alcance(self):
        self.client.force_login(self.local)
        libro = load_workbook(self.archivo("indicadores", "xlsx"))
        filas = list(libro.active.values)
        self.assertIn(("Requerimientos", "Total de requerimientos", 1), filas)
        self.assertIn(("Satisfacción", "Encuestas respondidas", 1), filas)
        self.assertIn(("Satisfacción", "Satisfacción promedio (1 a 5)", 4), filas)
        self.assertIn(("Plazos preliminares", "Cumplimiento preliminar", "100 %"), filas)
        self.assertIn(("Puntajes", "5 / 5", 0), filas)
        libro.close()
        texto = "\n".join(p.extract_text() for p in PdfReader(self.archivo("indicadores", "pdf")).pages)
        self.assertIn("Satisfacción promedio", texto)
        self.assertIn("Cumplimiento preliminar", texto)
        self.assertNotIn("Comentario privado", texto)
        self.assertNotIn(self.b.nombre, texto)

    def test_acceso_y_manipulacion_de_filtros(self):
        for reporte in ("requerimientos", "indicadores"):
            for formato in ("xlsx", "pdf"):
                self.assertEqual(self.client.get(self.ruta(reporte, formato)).status_code, 401)
        self.client.force_login(self.sin_asignacion)
        self.assertEqual(self.client.get(self.ruta("requerimientos", "pdf")).status_code, 403)
        self.client.force_login(self.local)
        url = self.ruta("requerimientos", "xlsx")
        for consulta in ({"establecimiento_id": self.b.pk}, {"estado": ["PENDIENTE", "RESUELTO"]},
                         {"estado": "BORRADO"}, {"folio": "PLC-1"}, {"situacion_plazo": "DESCONOCIDA"}):
            self.assertEqual(self.client.get(url, consulta).status_code, 400)
        self.assertEqual(self.client.get(self.ruta("indicadores", "pdf"), {"alcance": "global"}).status_code, 400)
        self.assertEqual(self.client.post(url).status_code, 405)
        libro = load_workbook(self.archivo("requerimientos", "xlsx", {"establecimiento": self.b.nombre}))
        self.assertEqual(libro.active["A7"].value, "Sin registros que coincidan con los filtros.")
        self.assertNotIn(self.b.nombre, libro.active["A3"].value)
        libro.close()
        pdf = self.archivo("requerimientos", "pdf", {"folio": f"PLC-{self.ajeno.pk:04d}"})
        self.assertIn("Sin registros", PdfReader(pdf).pages[0].extract_text())


class FormatosReporteTests(SimpleTestCase):
    def test_excel_almacena_texto_como_texto(self):
        textos = ("=1+1", "+42", "-42", "@SUM(1)", "\t=1+1")
        archivo = crear_excel("OIRS", ("Texto",), [(texto,) for texto in textos], ("Fecha", "Filtros", "Nota"))
        libro = load_workbook(archivo)
        for numero, texto in enumerate(textos, start=7):
            celda = libro.active.cell(numero, 1)
            self.assertEqual(celda.value, texto)
            self.assertEqual(celda.data_type, "s")
        libro.close()
        with ZipFile(archivo) as contenedor:
            self.assertNotIn(b"<f>", contenedor.read("xl/worksheets/sheet1.xml"))

    def test_pdf_multipagina_repite_encabezados_y_escapa_texto(self):
        filas = [(f"PLC-{i:04d}", "CESFAM <A> & B", "20-11-2026", "Pendiente",
                  "11-12-2026", "Dentro del plazo", None) for i in range(1, 121)]
        archivo = crear_pdf("OIRS", COLUMNAS_REQUERIMIENTOS, filas, ("Fecha", "Filtros", "Nota"))
        paginas = PdfReader(archivo).pages
        self.assertGreater(len(paginas), 1)
        for pagina in paginas:
            self.assertIn("Folio", pagina.extract_text())
        self.assertIn("CESFAM <A> & B", paginas[0].extract_text())
        self.assertIn("PLC-0120", paginas[-1].extract_text())
