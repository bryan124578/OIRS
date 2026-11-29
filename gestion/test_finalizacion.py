from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .models import AsignacionEstablecimiento, AvisoCorreoInterno, CategoriaSolicitud, Establecimiento, PoliticaPlazo, Requerimiento, SubcategoriaSolicitud
from .notificaciones import notificar_requerimiento
from .plazos import CalendarioPlazos
from .roles import COORDINACION_ESTABLECIMIENTO


class OperacionFinalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_roles_oirs", stdout=StringIO())
        cls.admin = get_user_model().objects.create_superuser(username="tecnica_ficticia")
        cls.sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        cls.otra = Establecimiento.objects.get(nombre="CESFAM Padre Las Casas")
        cls.rol = Group.objects.get(name=COORDINACION_ESTABLECIMIENTO)
        cls.local = get_user_model().objects.create_user(username="local_ficticio")
        cls.local.groups.add(cls.rol)
        AsignacionEstablecimiento.objects.create(usuario=cls.local, establecimiento=cls.sede)

    def test_gestion_cuentas_hash_auditoria_y_sin_escalamiento(self):
        cliente = Client(enforce_csrf_checks=True)
        alta = reverse("cuentas_oirs")
        auditoria = reverse("auditoria_oirs")
        cliente.force_login(self.local)
        self.assertEqual(cliente.get(alta).status_code, 403)
        self.assertEqual(cliente.get(auditoria).status_code, 403)
        cliente.force_login(self.admin)
        self.assertEqual(cliente.get(alta).status_code, 200)
        clave = "Zueva-Laguna88!Evaluacion"
        datos = {"username": "ficticio_nuevo", "is_active": "on", "rol": self.rol.pk,
                 "sedes": [self.sede.pk], "clave": clave, "confirmar": clave, "is_superuser": "on", "is_staff": "on"}
        self.assertEqual(cliente.post(alta, datos).status_code, 403)
        csrf = {"HTTP_X_CSRFTOKEN": cliente.cookies["csrftoken"].value}
        permiso = Permission.objects.get(content_type__app_label="auth", codename="change_user")
        self.rol.permissions.add(permiso)
        self.assertEqual(cliente.post(alta, datos, **csrf).status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username=datos["username"]).exists())
        self.rol.permissions.remove(permiso)
        self.assertEqual(cliente.post(alta, datos, **csrf).status_code, 302)
        cuenta = get_user_model().objects.get(username=datos["username"])
        self.assertTrue(cuenta.check_password(clave))
        self.assertFalse(cuenta.is_superuser or cuenta.is_staff)
        self.assertFalse(cuenta.user_permissions.exists())
        protegida = reverse("editar_cuenta_oirs", args=[self.admin.pk])
        self.assertEqual(cliente.post(protegida, datos, **csrf).status_code, 404)
        edicion = reverse("editar_cuenta_oirs", args=[cuenta.pk])
        self.assertEqual(cliente.post(edicion, {**datos, "is_active": "", "clave": "", "confirmar": ""}, **csrf).status_code, 302)
        cuenta.refresh_from_db()
        self.assertFalse(cuenta.is_active)
        self.assertEqual(LogEntry.objects.filter(user=self.admin).count(), 2)
        self.assertNotContains(cliente.get(auditoria), clave)

    def test_catalogo_relacionado_y_conservacion_de_etiqueta(self):
        categoria = CategoriaSolicitud.objects.get(nombre="Tiempo de espera")
        otra_categoria = CategoriaSolicitud.objects.get(nombre="Otro")
        sub = SubcategoriaSolicitud.objects.create(categoria=categoria, nombre="Subcategoría ficticia")
        datos = {"type": "Consulta", "establishment": self.sede.nombre, "category": categoria.nombre,
                 "subcategory": str(sub.pk), "subject": "Registro ficticio", "description": "Prueba integral"}
        ruta = reverse("api_requerimientos")
        self.assertEqual(self.client.post(ruta, {**datos, "category": otra_categoria.nombre}, content_type="application/json").status_code, 400)
        resultado = self.client.post(ruta, datos, content_type="application/json")
        self.assertEqual(resultado.status_code, 201)
        req = Requerimiento.objects.get(pk=resultado.json()["id"])
        self.assertEqual((req.categoria_catalogo_id, req.subcategoria_catalogo_id), (categoria.pk, sub.pk))
        categoria.nombre = "Nombre editado de prueba"
        categoria.activa = False
        categoria.save()
        req.refresh_from_db()
        self.assertEqual(req.categoria_solicitud, "Tiempo de espera")
        respuesta = self.client.post(ruta, {**datos, "category": categoria.nombre}, content_type="application/json")
        self.assertEqual(respuesta.status_code, 400)

    def test_politicas_versionadas_y_filtros_respetan_sede(self):
        campos = {"tipo_solicitud": "Consulta", "categoria_solicitud": "Tiempo de espera", "responsable_gestion": self.local}
        anterior = Requerimiento.objects.create(establecimiento=self.sede, asunto="Anterior", **campos)
        self.client.force_login(self.admin)
        politica = reverse("politicas_oirs")
        self.assertEqual(self.client.post(politica, {"dias_habiles": 2, "umbral": 3, "motivo": "Ficticio"}).status_code, 200)
        self.assertFalse(PoliticaPlazo.objects.exists())
        self.assertEqual(self.client.post(politica, {"dias_habiles": 2, "umbral": 1, "motivo": "Ficticio"}).status_code, 302)
        nuevo = Requerimiento.objects.create(establecimiento=self.sede, asunto="Nuevo", **campos)
        Requerimiento.objects.create(establecimiento=self.otra, asunto="Ajeno", **campos)
        calendario = CalendarioPlazos.desde_base()
        self.assertNotEqual(calendario.parametros(anterior.creado_en), (2, 1))
        self.assertEqual(calendario.parametros(nuevo.creado_en), (2, 1))
        self.client.force_login(self.local)
        hoy = timezone.localdate()
        filtros = {"tipo": "Consulta", "categoria": "Tiempo de espera", "responsable": self.local.pk,
                   "desde": (hoy - timedelta(days=1)).isoformat(), "hasta": (hoy + timedelta(days=1)).isoformat()}
        panel = reverse("api_indicadores")
        self.assertEqual(self.client.get(panel, filtros).json()["requerimientos"]["total"], 2)
        self.assertEqual(self.client.get(panel, {**filtros, "establecimiento": self.otra.nombre}).json()["requerimientos"]["total"], 0)
        self.assertEqual(self.client.get(panel, {**filtros, "desde": "2026-02-30"}).status_code, 400)
        lista = self.client.get(reverse("api_requerimientos"), filtros).json()["requests"]
        self.assertEqual({r["code"] for r in lista}, {f"PLC-{anterior.pk:04d}", f"PLC-{nuevo.pk:04d}"})
        exportar = self.client.get(reverse("descargar_reporte", args=["indicadores", "xlsx"]), filtros)
        self.assertEqual(exportar.status_code, 200)
        libro = load_workbook(BytesIO(b"".join(exportar.streaming_content)))
        self.assertIn(("Requerimientos", "Total de requerimientos", 2), list(libro.active.values))

    @override_settings(OIRS_AVISOS_INTERNOS_CORREO=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_correo_interno_revoca_alcance_y_evitar_duplicados(self):
        self.local.email = "ficticio@example.invalid"
        self.local.save(update_fields=["email"])
        req = Requerimiento.objects.create(establecimiento=self.sede, asunto="Dato privado ficticio")
        destinatario = [(self.local.pk, (self.sede.pk,))]
        self.assertEqual(notificar_requerimiento(req, "NUEVO", destinatario), 1)
        self.assertEqual(notificar_requerimiento(req, "NUEVO", destinatario), 0)
        notificar_requerimiento(req, "VENCIDO", destinatario)
        vencido = AvisoCorreoInterno.objects.get(notificacion__tipo="VENCIDO")
        with patch("gestion.correo.send_mail", side_effect=OSError("Error ficticio reservado")):
            call_command("enviar_avisos_oirs", stdout=StringIO())
        vencido.refresh_from_db()
        self.assertEqual((vencido.estado, vencido.intentos), ("FALLIDO", 1))
        call_command("enviar_avisos_oirs", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertNotIn(req.asunto, mail.outbox[0].body)
        vencido.refresh_from_db()
        self.assertEqual((vencido.estado, vencido.intentos), ("ACEPTADO", 2))
        notificar_requerimiento(req, "PROXIMO", destinatario)
        AsignacionEstablecimiento.objects.filter(usuario=self.local).delete()
        call_command("enviar_avisos_oirs", stdout=StringIO())
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(AvisoCorreoInterno.objects.get(notificacion__tipo="PROXIMO").estado, "CANCELADO")
