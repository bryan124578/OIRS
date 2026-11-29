import re
from datetime import date, datetime, timedelta, timezone as utc_timezone
from io import StringIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.admin.models import LogEntry
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models.deletion import ProtectedError
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from .models import AsignacionEstablecimiento, EncuestaSatisfaccion, Establecimiento, Feriado, HistorialRequerimiento, NotificacionInterna, Requerimiento, Solicitante
from .notificaciones import alcances_destinatarios, notificar_requerimiento
from .plazos import SANTIAGO, CalendarioPlazos, SituacionPlazo
from .seguimiento import huella_codigo
from .servicios import cambiar_estado_requerimiento, guardar_requerimiento
from .roles import (
    ADMINISTRADOR, COORDINACION_DSM, COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO,
)


def cuenta_oirs(*grupos, staff=False, active=True, superuser=False):
    user = Mock(
        pk=987654, is_authenticated=True, is_active=active, is_staff=staff, is_superuser=superuser,
    )
    user.groups.filter.return_value.values_list.return_value = grupos
    return user


class PreparacionUsuariosDemoTests(TestCase):
    def test_crea_cuentas_sin_contrasena_y_preserva_existentes(self):
        call_command("preparar_roles_oirs", stdout=StringIO())
        call_command("preparar_usuarios_demo", stdout=StringIO())
        usuarios = get_user_model().objects
        self.assertEqual(usuarios.count(), 7)
        self.assertEqual(AsignacionEstablecimiento.objects.count(), 6)
        usuario = usuarios.get(username="oirs_pulmahue")
        self.assertFalse(usuario.has_usable_password())
        self.assertFalse(usuario.is_staff)
        usuario.set_password("valor exclusivamente ficticio")
        usuario.save(update_fields=["password"])
        call_command("preparar_usuarios_demo", stdout=StringIO())
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password("valor exclusivamente ficticio"))
        self.assertEqual(AsignacionEstablecimiento.objects.count(), 6)


class RegistroRequerimientoTests(TestCase):
    def setUp(self):
        self.url = reverse("api_requerimientos")
        self.payload = {
            "type": "Consulta",
            "establishment": "CESFAM Pulmahue",
            "category": "Tiempo de espera",
            "subject": "Consulta ficticia",
            "description": "Datos ficticios de prueba.",
            "contact": "prueba@example.com",
        }

    def post(self, data, **headers):
        return self.client.post(self.url, data, content_type="application/json", **headers)

    def test_alta_identificada_normaliza_rut_y_protege_contacto(self):
        response = self.post({**self.payload, "nombres": "Persona", "apellidos": "Ficticia",
                              "tipo_documento": "RUT", "documento": "1.234.567-4",
                              "medio": "TELEFONO", "telefono": "+56 9 1234 5678"})
        self.assertEqual(response.status_code, 201, response.json())
        salida = response.json()
        registro = Requerimiento.objects.get(pk=salida["id"])
        self.assertEqual(registro.solicitante.documento, "1234567-4")
        self.assertEqual(registro.solicitante.telefono, "+56912345678")
        self.assertEqual(registro.tipo_solicitud, "Consulta")
        self.assertEqual(registro.categoria_solicitud, "Tiempo de espera")
        consulta = self.client.post(reverse("api_seguimiento"), {
            "folio": salida["code"], "codigo": salida["trackingCode"],
        })
        self.assertEqual(set(consulta.json()), {"code", "status", "createdDate"})

    def test_documento_alternativo_y_contacto_condicional(self):
        datos = {**self.payload, "nombres": "Persona", "apellidos": "Ficticia",
                 "tipo_documento": "ALTERNATIVO", "documento": "FICTICIO-0123", "contact": ""}
        for cambios, campo in (({"medio": "CORREO"}, "contact"), ({"medio": "TELEFONO"}, "telefono"),
                               ({"medio": "PRESENCIAL", "nombres": ""}, "nombres"),
                               ({"medio": "PRESENCIAL", "tipo_documento": "RUT", "documento": "1234567-0"}, "documento")):
            respuesta = self.post({**datos, **cambios})
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn(campo, respuesta.json()["fields"])
        self.assertFalse(Solicitante.objects.exists())
        self.assertEqual(self.post({**datos, "medio": "PRESENCIAL"}).status_code, 201)

    def test_registro_publico_con_csrf_y_respuesta_sin_datos_personales(self):
        self.client = Client(enforce_csrf_checks=True)
        page = self.client.get(reverse("inicio"))
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page.content)[1].decode()
        row = Requerimiento(id=27, creado_en=timezone.now())
        with patch("gestion.views.guardar_requerimiento", return_value=row) as create:
            response = self.post(self.payload, HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["code"], "PLC-0027")
        self.assertEqual(set(response.json()), {"id", "code", "trackingCode", "status", "createdAt"})
        create.assert_called_once()
        esperado = Requerimiento(
            nombre_ciudadano="",
            rut_ciudadano="",
            correo_ciudadano="prueba@example.com",
            establecimiento=Establecimiento.objects.get(nombre="CESFAM Pulmahue"),
            establecimiento_original="CESFAM Pulmahue",
            asunto="[Consulta] Consulta ficticia",
            descripcion=(
                "Tipo: Consulta | Categoría: Tiempo de espera | "
                "Canal: Formulario web\n\nDatos ficticios de prueba."
            ),
        )
        guardado = create.call_args.args[0]
        for nombre in ("nombre_ciudadano", "rut_ciudadano", "correo_ciudadano", "establecimiento_id",
                       "establecimiento_original", "asunto", "descripcion"):
            self.assertEqual(getattr(guardado, nombre), getattr(esperado, nombre))

    def test_rechaza_envio_sin_csrf(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(reverse("inicio"))
        with patch("gestion.views.guardar_requerimiento") as create:
            self.assertEqual(self.post(self.payload).status_code, 403)
        create.assert_not_called()

    def test_datos_invalidos_no_se_guardan(self):
        with patch("gestion.views.guardar_requerimiento") as create:
            for field, value in (
                ("subject", "  "), ("subject", "a" * 101),
                ("description", "a" * 1001), ("description", {"text": "dato"}),
                ("contact", "correo-invalido"), ("establishment", ""),
                ("type", "valor-ajeno"), ("category", "valor-ajeno"),
                ("channel", "valor-ajeno"),
            ):
                with self.subTest(field=field, value=value):
                    response = self.post({**self.payload, field: value})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(field, response.json()["fields"])
                    self.assertNotContains(response, "valor-ajeno", status_code=400)
        create.assert_not_called()

    def test_formato_invalido(self):
        with patch("gestion.views.guardar_requerimiento") as create:
            self.assertEqual(self.post("{").status_code, 400)
            self.assertEqual(self.post("[]").status_code, 400)
            self.assertEqual(self.client.post(self.url, self.payload).status_code, 415)
        create.assert_not_called()

    def test_listado_privado(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)


@override_settings(CACHES={
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "oirs-seguimiento-pruebas",
    }
})
class SeguimientoRequerimientoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.url = reverse("api_seguimiento")

    def test_folio_normalizado_y_respuesta_publica_minima(self):
        with patch.object(Requerimiento.objects, "filter") as filtro:
            filtro.return_value.values.return_value.first.return_value = {
                "estado": Requerimiento.Estado.PENDIENTE,
                "creado_en": datetime(2026, 11, 26, 1, tzinfo=utc_timezone.utc),
            }
            response = self.client.post(self.url, {"codigo": "a" * 43, "folio": " plc-0002 "})
            filtro.assert_called_once_with(pk=2, seguimiento_hash=huella_codigo("a" * 43))
            filtro.return_value.values.assert_called_once_with("pk", "estado", "etapa", "creado_en", "resuelto_en")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "code": "PLC-0002", "status": "Pendiente", "createdDate": "2026-11-25",
        })
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_formato_invalido_no_consulta_postgresql(self):
        with patch.object(Requerimiento.objects, "filter") as filtro:
            for folio in ("", "PLC-2", "PLC-0000", "PLC-00002", "PLC-9223372036854775808"):
                with self.subTest(folio=folio):
                    self.assertEqual(self.client.post(self.url, {"codigo": "a" * 43, "folio": folio}).status_code, 400)
        filtro.assert_not_called()

    def test_folio_inexistente_y_metodo_no_permitido(self):
        with patch.object(Requerimiento.objects, "filter") as filtro:
            filtro.return_value.values.return_value.first.return_value = None
            self.assertEqual(self.client.post(self.url, {"codigo": "a" * 43, "folio": "PLC-9999"}).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_requiere_codigo_correcto_y_no_distingue_folio_ajeno(self):
        sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        antiguo = Requerimiento.objects.create(establecimiento=sede, asunto="Histórico")
        valido = Requerimiento.objects.create(
            establecimiento=sede, asunto="Actual", seguimiento_hash=huella_codigo("a" * 43),
        )
        folio = f"PLC-{valido.pk:04d}"
        casos = (
            {"folio": folio},
            {"folio": folio, "codigo": "b" * 43},
            {"folio": f"PLC-{antiguo.pk:04d}", "codigo": "a" * 43},
            {"folio": "PLC-9999", "codigo": "a" * 43},
        )
        respuestas = [self.client.post(self.url, caso) for caso in casos]
        self.assertTrue(all(res.status_code == 404 for res in respuestas))
        self.assertEqual(len({res.content for res in respuestas}), 1)
        self.assertEqual(self.client.post(self.url, {"folio": folio, "codigo": "a" * 43}).status_code, 200)
        navegador = Client(enforce_csrf_checks=True)
        self.assertEqual(navegador.post(self.url, {"folio": folio, "codigo": "a" * 43}).status_code, 403)

    def test_reemision_interactiva_invalida_codigo_y_audita_sin_secretos(self):
        cuenta = get_user_model().objects.create_user(username="tecnica_ficticia", is_superuser=True)
        sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        registro = Requerimiento.objects.create(
            establecimiento=sede, asunto="Prueba", seguimiento_hash=huella_codigo("a" * 43),
        )
        folio = f"PLC-{registro.pk:04d}"
        salida = StringIO()
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), patch(
            "builtins.input", side_effect=[cuenta.username, "VERIFICADO"],
        ), patch("gestion.management.commands.reemitir_seguimiento.getpass", return_value="ficticia"), patch(
            "gestion.management.commands.reemitir_seguimiento.authenticate", return_value=cuenta,
        ):
            call_command("reemitir_seguimiento", folio, stdout=salida)
        codigo = salida.getvalue().split()[-1]
        registro.refresh_from_db()
        self.assertEqual(registro.seguimiento_hash, huella_codigo(codigo))
        self.assertEqual(self.client.post(self.url, {"folio": folio, "codigo": "a" * 43}).status_code, 404)
        self.assertEqual(self.client.post(self.url, {"folio": folio, "codigo": codigo}).status_code, 200)
        self.assertNotIn(codigo, LogEntry.objects.get(object_id=str(registro.pk)).change_message)

    def test_limite_por_ip_antes_de_consultar_postgresql(self):
        with patch.object(Requerimiento.objects, "filter") as filtro:
            filtro.return_value.values.return_value.first.return_value = None
            for _ in range(15):
                self.assertEqual(self.client.post(self.url, {"codigo": "a" * 43, "folio": "PLC-0001"}).status_code, 404)
            limited = self.client.post(self.url, {"codigo": "a" * 43, "folio": "PLC-0001"}, HTTP_X_FORWARDED_FOR="192.0.2.2")
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.headers["Retry-After"], "60")
            self.assertIn("no-store", limited.headers["Cache-Control"])
            self.assertEqual(filtro.call_count, 15)
            other = self.client.post(self.url, {"codigo": "a" * 43, "folio": "PLC-0001"}, REMOTE_ADDR="192.0.2.2")
            self.assertEqual(other.status_code, 404)


class BandejaRequerimientoTests(TestCase):
    def setUp(self):
        self.lista = reverse("api_requerimientos")
        self.detalle = reverse("api_detalle_requerimiento", args=["PLC-0002"])
        self.registro = Requerimiento(
            id=2, establecimiento=Establecimiento(nombre="CESFAM Pulmahue"), asunto="Asunto ficticio",
            descripcion="Descripción ficticia", estado=Requerimiento.Estado.PENDIENTE,
            creado_en=timezone.now(), nombre_ciudadano="Dato privado",
        )

    def cuenta(self, staff=True, permiso=True, activa=True):
        grupos = (ADMINISTRADOR,) if staff else ()
        user = cuenta_oirs(*grupos, staff=staff, active=activa)
        user.has_perm.side_effect = lambda name: permiso and name == "gestion.view_requerimiento"
        return user

    def test_visitante_no_puede_acceder_incluso_con_perfil_simulado(self):
        with patch.object(Requerimiento.objects, "select_related") as lista, patch.object(
            Requerimiento.objects, "filter"
        ) as detalle:
            for url in (self.lista, self.detalle):
                response = self.client.get(url, {"profile": "admin"})
                self.assertEqual(response.status_code, 401)
                self.assertIn("no-store", response.headers["Cache-Control"])
        lista.assert_not_called()
        detalle.assert_not_called()

    def test_cuentas_sin_acceso_son_rechazadas_antes_de_consultar(self):
        for user in (self.cuenta(staff=False), self.cuenta(permiso=False), self.cuenta(activa=False)):
            with patch("django.contrib.auth.get_user", return_value=user), patch.object(
                Requerimiento.objects, "select_related"
            ) as lista, patch.object(Requerimiento.objects, "filter") as detalle:
                for url in (self.lista, self.detalle):
                    self.assertEqual(self.client.get(url).status_code, 403)
                lista.assert_not_called()
                detalle.assert_not_called()

    def test_lista_aplica_los_tres_filtros_y_envia_solo_el_resumen(self):
        with patch("django.contrib.auth.get_user", return_value=self.cuenta()), patch.object(
            Requerimiento.objects, "select_related"
        ) as consulta, patch.object(Requerimiento.objects, "order_by") as opciones:
            por_folio = consulta.return_value.only.return_value.filter
            por_estado = por_folio.return_value.filter
            por_establecimiento = por_estado.return_value.filter
            por_establecimiento.return_value = [self.registro]
            opciones.return_value.values_list.return_value.distinct.return_value = [
                "CESFAM Pulmahue",
            ]
            response = self.client.get(self.lista, {
                "folio": " plc-0002 ", "estado": "PENDIENTE", "establecimiento": "CESFAM Pulmahue",
            })
        por_folio.assert_called_once_with(pk=2)
        por_estado.assert_called_once_with(estado="PENDIENTE")
        por_establecimiento.assert_called_once_with(establecimiento__nombre="CESFAM Pulmahue")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["establishments"], ["CESFAM Pulmahue"])
        item = response.json()["requests"][0]
        self.assertEqual(item["detailUrl"], self.detalle)
        self.assertEqual(set(item), {"code", "status", "createdAt", "subject", "establishment", "detailUrl", "plazo"})

    def test_detalle_autorizado_y_folio_inexistente(self):
        with patch("django.contrib.auth.get_user", return_value=self.cuenta()), patch.object(
            Requerimiento.objects, "filter"
        ) as consulta:
            resultado = consulta.return_value.select_related.return_value.only.return_value
            resultado.first.side_effect = [self.registro, None]
            response = self.client.get(self.detalle)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["description"], self.registro.descripcion)
            self.assertNotContains(response, "Dato privado")
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertEqual(self.client.get(self.detalle).status_code, 404)
            self.assertEqual(self.client.post(self.detalle).status_code, 405)

    def test_filtros_invalidos(self):
        with patch("django.contrib.auth.get_user", return_value=self.cuenta()):
            self.assertEqual(self.client.get(self.lista, {"folio": "PLC-2"}).status_code, 400)
            self.assertEqual(self.client.get(self.lista, {"estado": "Cerrada"}).status_code, 400)

    def test_detalle_ofrece_estados_del_modelo_solo_con_permiso_de_cambio(self):
        user = self.cuenta()
        user.has_perm.side_effect = lambda permission: permission in {
            "gestion.view_requerimiento", "gestion.change_requerimiento",
        }
        with patch("django.contrib.auth.get_user", return_value=user), patch.object(
            Requerimiento.objects, "filter"
        ) as consulta:
            consulta.return_value.select_related.return_value.only.return_value.first.return_value = self.registro
            response = self.client.get(self.detalle)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("stateUpdate", response.json())
        self.assertEqual(response.json()["resolucion"]["acciones"], [])


class CambioEstadoRequerimientoTests(TestCase):
    def setUp(self):
        self.url = reverse("api_cambiar_estado", args=[27])
        self.client = Client(enforce_csrf_checks=True)
        page = self.client.get(reverse("inicio"))
        self.token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page.content)[1].decode()
        self.user = cuenta_oirs(ADMINISTRADOR)
        self.user.has_perm.side_effect = lambda name: name == "gestion.change_requerimiento"

    def post(self, data, token=True, content_type="application/json"):
        headers = {"HTTP_X_CSRFTOKEN": self.token} if token else {}
        return self.client.post(self.url, data, content_type=content_type, **headers)

    def test_autorizado_no_puede_cambiar_estado_fuera_del_flujo(self):
        registro = Requerimiento.objects.create(pk=27, establecimiento=Establecimiento.objects.first(), asunto="Prueba")
        with patch("django.contrib.auth.get_user", return_value=self.user):
            for value in Requerimiento.Estado.values:
                with self.subTest(estado=value):
                    self.assertEqual(self.post({"status": value}).status_code, 409)
            registro.refresh_from_db()
            self.assertEqual(registro.estado, "PENDIENTE")

    def test_entradas_invalidas_no_escriben(self):
        with patch("django.contrib.auth.get_user", return_value=self.user), patch("gestion.views.cambiar_estado_requerimiento") as consulta:
            for data in ({}, {"status": "Cerrada"}, {"status": None}, {"status": ["RESUELTO"]}, "{", "[]"):
                with self.subTest(data=data):
                    self.assertEqual(self.post(data).status_code, 400)
            self.assertEqual(self.post("texto", content_type="text/plain").status_code, 415)
        consulta.assert_not_called()

    def test_autenticacion_permiso_y_csrf(self):
        with patch("gestion.views.cambiar_estado_requerimiento") as consulta:
            self.assertEqual(self.post({"status": "RESUELTO"}).status_code, 401)
            with patch("django.contrib.auth.get_user", return_value=self.user):
                self.assertEqual(self.post({"status": "RESUELTO"}, token=False).status_code, 403)
                self.user.has_perm.side_effect = lambda name: name == "gestion.view_requerimiento"
                self.assertEqual(self.post({"status": "RESUELTO"}).status_code, 403)
                self.user.has_perm.side_effect = lambda name: True
                self.user.groups.filter.return_value.values_list.return_value = (COORDINACION_DSM,)
                self.assertEqual(self.post({"status": "RESUELTO"}).status_code, 403)
        consulta.assert_not_called()

    def test_no_existe_y_solo_admite_post(self):
        with patch("django.contrib.auth.get_user", return_value=self.user), patch("gestion.views.cambiar_estado_requerimiento") as consulta:
            consulta.return_value = None
            self.assertEqual(self.post({"status": "RESUELTO"}).status_code, 404)
        self.assertEqual(self.client.get(self.url).status_code, 405)


@override_settings(SESSION_ENGINE="django.contrib.sessions.backends.signed_cookies")
class AccesoOIRSTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.acceso = reverse("oirs_auth:acceso")
        self.salida = reverse("oirs_auth:salir")
        self.modelo = get_user_model()
        self.user = self.modelo(pk=127, username="cuenta_prueba")
        self.password = "valor-ficticio-para-pruebas"
        self.user.set_password(self.password)

    def csrf(self, url):
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        return re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page.content)[1].decode()

    def test_portada_resuelve_acceso_y_salida_desde_config_urls(self):
        self.assertEqual(self.acceso, "/acceso/")
        self.assertEqual(self.salida, "/salir/")
        self.assertEqual(resolve(self.acceso).view_name, "oirs_auth:acceso")
        self.assertEqual(resolve(self.salida).view_name, "oirs_auth:salir")

        anonima = self.client.get("/")
        self.assertContains(anonima, f'href="{self.acceso}"')
        self.assertNotContains(anonima, f'action="{self.salida}"')

        with patch.object(self.modelo._default_manager, "get_by_natural_key", return_value=self.user), patch.object(
            self.modelo._default_manager, "get", return_value=self.user
        ), patch.object(self.user, "save"), patch("gestion.views.grupos_oirs", return_value=set()):
            response = self.client.post(
                self.acceso, {"username": self.user.username, "password": self.password},
                HTTP_X_CSRFTOKEN=self.csrf(self.acceso),
            )
            self.assertRedirects(response, "/", fetch_redirect_response=False)
            autenticada = self.client.get("/")
            self.assertContains(autenticada, f'<form method="post" action="{self.salida}">')
            self.assertContains(autenticada, "Cerrar sesión")

    def test_login_logout_sesion_y_rol(self):
        credentials = {"username": self.user.username, "password": self.password}
        token = self.csrf(self.acceso)
        manager = self.modelo._default_manager
        with patch.object(manager, "get_by_natural_key", return_value=self.user), patch.object(
            manager, "get", return_value=self.user
        ), patch.object(self.user, "save"), patch(
            "gestion.views.grupos_oirs", return_value={COORDINACION_DSM}
        ), patch.object(self.user, "has_perm", return_value=True):
            response = self.client.post(self.acceso, {**credentials, "next": "https://example.com/"}, HTTP_X_CSRFTOKEN=token)
            self.assertRedirects(response, reverse("inicio"), fetch_redirect_response=False)
            self.assertEqual(self.client.session["_auth_user_id"], str(self.user.pk))
            page = self.client.get(reverse("inicio"))
            self.assertContains(page, self.user.username)
            self.assertContains(page, "Coordinador OIRS DSM")
            self.assertEqual(self.client.get(self.salida).status_code, 405)
            self.assertEqual(self.client.post(self.salida).status_code, 403)
            token = self.csrf(reverse("inicio"))
            response = self.client.post(self.salida, HTTP_X_CSRFTOKEN=token)
            self.assertRedirects(response, reverse("inicio"), fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertContains(self.client.get(reverse("inicio")), "Ciudadano sin autenticación")
        self.assertEqual(self.client.get(reverse("api_requerimientos")).status_code, 401)

    def test_login_csrf_credenciales_invalidas_y_cuenta_inactiva(self):
        credentials = {"username": self.user.username, "password": self.password}
        token = self.csrf(self.acceso)
        self.assertEqual(self.client.post(self.acceso, credentials).status_code, 403)
        with patch.object(self.modelo._default_manager, "get_by_natural_key", return_value=self.user):
            response = self.client.post(self.acceso, {**credentials, "password": "incorrecta"}, HTTP_X_CSRFTOKEN=token)
            self.assertContains(response, "No se pudo iniciar sesión.")
            self.user.is_active = False
            response = self.client.post(self.acceso, credentials, HTTP_X_CSRFTOKEN=token)
            self.assertContains(response, "No se pudo iniciar sesión.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_roles_de_establecimiento_sin_acceso_global_incluso_con_permisos_directos(self):
        urls = [
            reverse("api_requerimientos"),
            reverse("api_detalle_requerimiento", args=["PLC-0001"]),
            reverse("admin:gestion_requerimiento_changelist"),
        ]
        for rol in (COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO):
            user = cuenta_oirs(ADMINISTRADOR, rol, staff=True)
            user.has_perm.return_value = True
            with patch("django.contrib.auth.get_user", return_value=user):
                for url in urls:
                    with self.subTest(rol=rol, url=url):
                        self.assertEqual(self.client.get(url).status_code, 403)
                token = self.csrf(self.acceso)
                update = reverse("api_cambiar_estado", args=[1])
                response = self.client.post(
                    update, {"status": "RESUELTO"}, content_type="application/json", HTTP_X_CSRFTOKEN=token,
                )
                self.assertEqual(response.status_code, 403)

    def test_dsm_puede_leer_sin_staff_pero_no_editar(self):
        user = cuenta_oirs(COORDINACION_DSM)
        user.has_perm.return_value = True
        with patch("django.contrib.auth.get_user", return_value=user), patch.object(
            Requerimiento.objects, "select_related"
        ) as registros, patch.object(Requerimiento.objects, "order_by") as establecimientos:
            registros.return_value.only.return_value = []
            establecimientos.return_value.values_list.return_value.distinct.return_value = []
            self.assertEqual(self.client.get(reverse("api_requerimientos")).status_code, 200)
            token = self.csrf(self.acceso)
            response = self.client.post(
                reverse("api_cambiar_estado", args=[1]), {"status": "RESUELTO"},
                content_type="application/json", HTTP_X_CSRFTOKEN=token,
            )
            self.assertEqual(response.status_code, 403)


class EncuestaSatisfaccionTests(TestCase):
    def setUp(self):
        self.url = reverse("api_encuestas")
        self.client = Client(enforce_csrf_checks=True)
        page = self.client.get(reverse("inicio"))
        self.assertContains(page, f'action="{self.url}"')
        self.token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page.content)[1].decode()

    def post(self, data, token=True, content_type="application/json"):
        headers = {"HTTP_X_CSRFTOKEN": self.token} if token else {}
        return self.client.post(self.url, data, content_type=content_type, **headers)

    def test_alta_anonima_con_comentario_y_respuesta_minima(self):
        with patch.object(EncuestaSatisfaccion.objects, "create") as create:
            response = self.post({"puntaje": 4, "comentario": "  Atención de prueba.  "})
        create.assert_called_once_with(puntaje=4, comentario="Atención de prueba.")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.json()), {"message"})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_extremos_y_comentario_opcional(self):
        with patch.object(EncuestaSatisfaccion.objects, "create") as create:
            for puntaje in (1, 5):
                self.assertEqual(self.post({"puntaje": puntaje}).status_code, 201)
                create.assert_called_with(puntaje=puntaje, comentario="")

    def test_rechaza_escrituras_invalidas(self):
        with patch.object(EncuestaSatisfaccion.objects, "create") as create:
            for data in (
                {}, {"puntaje": True}, {"puntaje": 4.0}, {"puntaje": "4"},
                {"puntaje": 0}, {"puntaje": 6}, {"puntaje": 3, "comentario": "x" * 501},
                {"puntaje": 3, "comentario": 42}, {"puntaje": 3, "comentario": "\x00"},
                {"puntaje": 3, "requerimiento": 1}, {"puntaje": 3, "nombre": "Dato"},
                '["lista"]', "{",
            ):
                with self.subTest(data=data):
                    self.assertEqual(self.post(data).status_code, 400)
            self.assertEqual(self.post("texto", content_type="text/plain").status_code, 415)
        create.assert_not_called()

    def test_exige_csrf_y_no_permite_lectura_publica(self):
        with patch.object(EncuestaSatisfaccion.objects, "create") as create:
            self.assertEqual(self.post({"puntaje": 4}, token=False).status_code, 403)
            self.assertEqual(self.client.get(self.url).status_code, 405)
            self.assertEqual(self.client.get(f"{self.url}1/").status_code, 404)
        create.assert_not_called()

    def test_dimensiones_anonimas_y_establecimiento_activo(self):
        sede = Establecimiento.objects.create(nombre="Sede ficticia encuesta")
        inactiva = Establecimiento.objects.create(nombre="Sede inactiva encuesta", activo=False)
        datos = {"puntaje": 5, "calidad": 4, "claridad": 3, "trato": 2, "establecimiento": sede.pk}
        self.assertEqual(self.post(datos).status_code, 201)
        encuesta = EncuestaSatisfaccion.objects.get()
        self.assertEqual((encuesta.calidad, encuesta.claridad, encuesta.trato), (4, 3, 2))
        self.assertEqual(encuesta.establecimiento_id, sede.pk)
        self.assertIsNone(encuesta.requerimiento_id)
        self.assertEqual(self.post({**datos, "claridad": True}).status_code, 400)
        self.assertEqual(self.post({**datos, "establecimiento": inactiva.pk}).status_code, 400)
        self.assertEqual(EncuestaSatisfaccion.objects.count(), 1)


class IndicadoresTests(TestCase):
    def setUp(self):
        self.url = reverse("api_indicadores")
        self.user = cuenta_oirs(COORDINACION_DSM)
        self.user.has_perm.side_effect = lambda name: name == "gestion.view_requerimiento"

    def obtener(self, requerimientos, encuestas, establecimientos):
        with patch("django.contrib.auth.get_user", return_value=self.user), patch.object(
            Requerimiento.objects, "aggregate", return_value=requerimientos
        ), patch.object(Requerimiento.objects, "values") as grupos, patch.object(
            EncuestaSatisfaccion.objects, "aggregate", return_value=encuestas
        ):
            grupos.return_value.annotate.return_value.order_by.return_value = [
                {"establecimiento__nombre": fila["establecimiento"], "total": fila["total"]} for fila in establecimientos
            ]
            response = self.client.get(self.url)
        grupos.assert_called_once_with("establecimiento_id", "establecimiento__nombre")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def test_indicadores_agregados_y_redondeo(self):
        requerimientos = {"total": 6, "pendientes": 3, "en_proceso": 2, "resueltos": 1}
        encuestas = {
            "total": 3, "promedio": 13 / 3, "puntaje_1": 0, "puntaje_2": 0,
            "puntaje_3": 0, "puntaje_4": 2, "puntaje_5": 1,
            "media_calidad": 4.5, "total_calidad": 2,
        }
        establecimientos = [{"establecimiento": "CESFAM Pulmahue", "total": 6}]
        expected = {
            "requerimientos": {**requerimientos, "porcentaje_resolucion": 16.67, "por_establecimiento": establecimientos},
            "encuestas": {
                "total": 3, "promedio": 4.33,
                "por_puntaje": [{"puntaje": value, "total": encuestas[f"puntaje_{value}"]} for value in range(1, 6)],
                "dimensiones": [
                    {"etiqueta": "Calidad de atención", "total": 2, "promedio": 4.5},
                    {"etiqueta": "Claridad de la información", "total": 0, "promedio": None},
                    {"etiqueta": "Trato recibido", "total": 0, "promedio": None},
                ],
            },
        }
        for rol in (COORDINACION_DSM, ADMINISTRADOR):
            self.user.groups.filter.return_value.values_list.return_value = (rol,)
            data = self.obtener(requerimientos, encuestas, establecimientos)
            self.assertEqual({key: data[key] for key in expected}, expected)

    def test_base_vacia_sin_division_por_cero(self):
        requerimientos = {"total": 0, "pendientes": 0, "en_proceso": 0, "resueltos": 0}
        encuestas = {"total": 0, "promedio": None, **{f"puntaje_{i}": 0 for i in range(1, 6)}}
        data = self.obtener(requerimientos, encuestas, [])
        self.assertEqual(data["requerimientos"]["porcentaje_resolucion"], 0)
        self.assertEqual(data["requerimientos"]["por_establecimiento"], [])
        self.assertIsNone(data["encuestas"]["promedio"])
        self.assertEqual([item["total"] for item in data["encuestas"]["por_puntaje"]], [0] * 5)
        self.assertIsNone(data["plazos"]["porcentaje_cumplimiento"])

    def test_acceso_directo_rechazado_antes_de_consultar(self):
        with patch.object(Requerimiento.objects, "aggregate") as req, patch.object(
            EncuestaSatisfaccion.objects, "aggregate"
        ) as enc:
            self.assertEqual(self.client.get(self.url).status_code, 401)
            self.assertEqual(self.client.post(self.url).status_code, 405)
            for grupos in ((), (COORDINACION_ESTABLECIMIENTO, ADMINISTRADOR), (DIRECCION_ESTABLECIMIENTO,)):
                user = cuenta_oirs(*grupos)
                user.has_perm.return_value = True
                with patch("django.contrib.auth.get_user", return_value=user):
                    self.assertEqual(self.client.get(self.url).status_code, 403)
            self.user.has_perm.side_effect = None
            self.user.has_perm.return_value = False
            with patch("django.contrib.auth.get_user", return_value=self.user):
                self.assertEqual(self.client.get(self.url).status_code, 403)
        req.assert_not_called()
        enc.assert_not_called()

    def test_fallo_de_conexion_no_expone_error_interno(self):
        with patch("django.contrib.auth.get_user", return_value=self.user), patch.object(
            Requerimiento.objects, "aggregate", side_effect=OperationalError("detalle interno")
        ):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertNotContains(response, "detalle interno", status_code=503)


class EstablecimientoTests(TestCase):
    def test_catalogo_publico_solo_ofrece_activos_y_guarda_la_relacion(self):
        sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        oculto = Establecimiento.objects.get(nombre="CESFAM Conunhuenu")
        oculto.activo = False
        oculto.save(update_fields=["activo"])
        page = self.client.get(reverse("inicio"))
        self.assertContains(page, f'<option value="{sede.nombre}">{sede.nombre}</option>', html=True)
        self.assertNotContains(page, f'<option value="{oculto.nombre}">{oculto.nombre}</option>', html=True)
        payload = {
            "type": "Consulta", "establishment": oculto.nombre, "category": "Tiempo de espera",
            "subject": "Prueba de catálogo", "description": "Texto de prueba sin datos personales.",
        }
        url = reverse("api_requerimientos")
        self.assertEqual(self.client.post(url, payload, content_type="application/json").status_code, 400)
        response = self.client.post(url, {**payload, "establishment": sede.nombre}, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        registro = Requerimiento.objects.get(pk=response.json()["id"])
        self.assertEqual(registro.establecimiento, sede)
        self.assertEqual(registro.establecimiento_original, sede.nombre)
        with self.assertRaises(ProtectedError):
            sede.delete()

    def test_nombre_unico_y_no_vacio(self):
        for nombre in ("CESFAM Pulmahue", ""):
            with self.subTest(nombre=nombre), self.assertRaises(IntegrityError), transaction.atomic():
                Establecimiento.objects.create(nombre=nombre)

    def test_catalogo_inactivo_se_conserva_en_informes_historicos(self):
        sede = Establecimiento.objects.create(nombre="Sede de prueba", activo=False)
        Requerimiento.objects.create(
            asunto="Prueba", descripcion="Ficticio", establecimiento=sede, establecimiento_original="Nombre histórico",
        )
        user = cuenta_oirs(COORDINACION_DSM)
        user.has_perm.return_value = True
        with patch("django.contrib.auth.get_user", return_value=user):
            lista = self.client.get(reverse("api_requerimientos"), {"establecimiento": sede.nombre}).json()
            panel = self.client.get(reverse("api_indicadores")).json()
        self.assertEqual([item["establishment"] for item in lista["requests"]], [sede.nombre])
        self.assertEqual(panel["requerimientos"]["por_establecimiento"], [{"establecimiento": sede.nombre, "total": 1}])


class MigracionEstablecimientosTests(TransactionTestCase):
    def test_conserva_texto_historico_y_relaciona_sin_perdidas(self):
        previo = [("gestion", "0001_initial")]
        nuevo = [("gestion", "0018_correo_verificado")]
        executor = MigrationExecutor(connection)
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(nuevo))
        executor.migrate(previo)
        modelo = executor.loader.project_state(previo).apps.get_model("gestion", "Requerimiento")
        registro = modelo.objects.create(
            asunto="Prueba histórica", descripcion="Ficticio", establecimiento="Nombre histórico de prueba",
        )
        executor = MigrationExecutor(connection)
        executor.migrate(nuevo)
        migrado = Requerimiento.objects.get(pk=registro.pk)
        self.assertEqual(migrado.asunto, registro.asunto)
        self.assertEqual(migrado.establecimiento_original, registro.establecimiento)
        self.assertEqual(migrado.establecimiento.nombre, registro.establecimiento)
        self.assertEqual(Establecimiento.objects.count(), 5)
        self.assertIsNone(migrado.resuelto_en)
        self.assertFalse(migrado.historial.exists())


class AislamientoEstablecimientosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_roles_oirs", stdout=StringIO())
        cls.a = Establecimiento.objects.get(nombre="CESFAM Padre Las Casas")
        cls.b = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        cls.req_a = guardar_requerimiento(Requerimiento(
            asunto="Identificador ficticio local A", descripcion="Detalle ficticio A",
            establecimiento=cls.a, establecimiento_original=cls.a.nombre,
        ))
        cls.req_b = guardar_requerimiento(Requerimiento(
            asunto="Identificador ficticio local B", descripcion="Detalle ficticio B",
            establecimiento=cls.b, establecimiento_original=cls.b.nombre,
            estado=Requerimiento.Estado.RESUELTO,
        ))
        EncuestaSatisfaccion.objects.create(requerimiento=cls.req_a, puntaje=2)
        EncuestaSatisfaccion.objects.create(requerimiento=cls.req_b, puntaje=4)
        EncuestaSatisfaccion.objects.create(puntaje=5)
        User = get_user_model()
        cls.coordinador = User.objects.create_user(username="prueba_coordinador", is_staff=True)
        cls.director = User.objects.create_user(username="prueba_director")
        cls.dsm = User.objects.create_user(username="prueba_dsm")
        cls.superusuario = User.objects.create_user(username="prueba_tecnica", is_staff=True, is_superuser=True)
        cls.coordinador.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO))
        cls.director.groups.add(Group.objects.get(name=DIRECCION_ESTABLECIMIENTO))
        cls.dsm.groups.add(Group.objects.get(name=COORDINACION_DSM))
        AsignacionEstablecimiento.objects.create(usuario=cls.coordinador, establecimiento=cls.a)
        AsignacionEstablecimiento.objects.create(usuario=cls.director, establecimiento=cls.b)

    def folio(self, registro):
        return f"PLC-{registro.pk:04d}"

    def test_responsabilidad_y_gestion_append_only_por_establecimiento(self):
        def ruta(req, operacion):
            return reverse("api_operar_requerimiento", args=[req.pk, operacion])
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(ruta(self.req_b, "asumir")).status_code, 404)
        self.client.force_login(self.coordinador)
        self.assertEqual(self.client.post(ruta(self.req_b, "asumir")).status_code, 404)
        datos = {"tipo": "INVESTIGACION", "descripcion": "Antecedentes ficticios",
                 "accion": "Revisión", "resultado": "Confirmado"}
        gestion = ruta(self.req_a, "gestionar")
        self.assertEqual(self.client.post(gestion, datos, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post(ruta(self.req_a, "asumir")).status_code, 201)
        self.assertEqual(self.client.post(ruta(self.req_a, "asumir")).status_code, 200)
        self.assertEqual(self.client.post(gestion, datos, content_type="application/json").status_code, 201)
        self.assertEqual(self.client.put(gestion, datos, content_type="application/json").status_code, 405)
        self.req_a.refresh_from_db()
        self.assertEqual(self.req_a.responsable_gestion, self.coordinador)
        self.assertEqual(list(self.req_a.gestiones.values_list("tipo", flat=True)), ["ASIGNACION", "INVESTIGACION"])

    def test_filtros_detalle_e_indicadores_se_limitaron_a_cada_asignacion(self):
        for user, propio, ajeno, promedio in (
            (self.coordinador, self.req_a, self.req_b, 2),
            (self.director, self.req_b, self.req_a, 4),
        ):
            with self.subTest(usuario=user.username):
                self.client.force_login(user)
                page = self.client.get(reverse("inicio"))
                self.assertContains(page, 'data-page="bandeja"')
                lista_url = reverse("api_requerimientos")
                lista = self.client.get(lista_url).json()
                self.assertEqual([item["code"] for item in lista["requests"]], [self.folio(propio)])
                self.assertEqual(lista["establishments"], [propio.establecimiento.nombre])
                for parametros in ({"folio": self.folio(ajeno)}, {"establecimiento": ajeno.establecimiento.nombre}):
                    self.assertEqual(self.client.get(lista_url, parametros).json()["requests"], [])
                detalle = reverse("api_detalle_requerimiento", args=[self.folio(propio)])
                datos_detalle = self.client.get(detalle).json()
                self.assertNotIn("stateUpdate", datos_detalle)
                self.assertEqual([item["action"] for item in datos_detalle["history"]], ["Creación"])
                detalle_ajeno = reverse("api_detalle_requerimiento", args=[self.folio(ajeno)])
                self.assertEqual(self.client.get(detalle_ajeno).status_code, 404)
                indicadores = self.client.get(reverse("api_indicadores")).json()
                self.assertEqual(indicadores["requerimientos"]["por_establecimiento"], [
                    {"establecimiento": propio.establecimiento.nombre, "total": 1},
                ])
                self.assertEqual(indicadores["encuestas"]["total"], 1)
                self.assertEqual(indicadores["encuestas"]["promedio"], promedio)
                self.assertEqual(sum(item["total"] for item in indicadores["plazos"]["por_situacion"]), 1)
                self.assertEqual(self.client.get(reverse("admin:gestion_feriado_changelist")).status_code, 403 if user.is_staff else 302)

    def test_grupo_global_y_permiso_directo_no_amplian_un_rol_local(self):
        self.coordinador.groups.add(Group.objects.get(name=ADMINISTRADOR))
        self.coordinador.user_permissions.add(Permission.objects.get(
            content_type__app_label="gestion", content_type__model="requerimiento", codename="change_requerimiento",
        ))
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.coordinador)
        page = self.client.get(reverse("inicio"))
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', page.content)[1].decode()
        data = self.client.get(reverse("api_requerimientos")).json()
        self.assertEqual([item["code"] for item in data["requests"]], [self.folio(self.req_a)])
        for registro in (self.req_a, self.req_b):
            url = reverse("api_cambiar_estado", args=[registro.pk])
            response = self.client.post(url, {"status": "EN_PROCESO"}, content_type="application/json", HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 403)

    def test_sin_asignacion_o_con_sede_inactiva_no_hay_acceso(self):
        self.client.force_login(self.director)
        self.b.activo = False
        self.b.save(update_fields=["activo"])
        self.assertNotContains(self.client.get(reverse("inicio")), 'data-page="bandeja"')
        for url in (reverse("api_requerimientos"), reverse("api_indicadores"),
                    reverse("api_detalle_requerimiento", args=[self.folio(self.req_b)])):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.b.activo = True
        self.b.save(update_fields=["activo"])
        AsignacionEstablecimiento.objects.filter(usuario=self.director).delete()
        self.assertEqual(self.client.get(reverse("api_requerimientos")).status_code, 403)

    def test_admin_aplica_el_alcance_y_restringe_gestion_de_asignaciones(self):
        self.client.force_login(self.coordinador)
        listado = reverse("admin:gestion_requerimiento_changelist")
        pagina = self.client.get(listado)
        self.assertContains(pagina, self.req_a.asunto)
        self.assertNotContains(pagina, self.req_b.asunto)
        self.assertNotContains(pagina, self.b.nombre)
        filtrada = self.client.get(listado, {"establecimiento__id__exact": self.b.pk})
        self.assertNotContains(filtrada, self.req_b.asunto)
        propio = reverse("admin:gestion_requerimiento_change", args=[self.req_a.pk])
        ajeno = reverse("admin:gestion_requerimiento_change", args=[self.req_b.pk])
        self.assertContains(self.client.get(propio), self.req_a.asunto)
        self.assertNotContains(self.client.get(ajeno, follow=True), self.req_b.asunto)
        self.assertEqual(self.client.post(propio, {"asunto": "Intento"}).status_code, 403)
        asignaciones = reverse("admin:gestion_asignacionestablecimiento_changelist")
        self.assertEqual(self.client.get(asignaciones).status_code, 403)
        self.client.force_login(self.superusuario)
        self.assertEqual(self.client.get(asignaciones).status_code, 200)

    def test_perfiles_globales_y_unicidad_de_asignacion(self):
        for user in (self.dsm, self.superusuario):
            self.client.force_login(user)
            data = self.client.get(reverse("api_indicadores")).json()
            self.assertEqual(data["requerimientos"]["total"], 2)
            self.assertEqual(data["encuestas"]["total"], 3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AsignacionEstablecimiento.objects.create(usuario=self.coordinador, establecimiento=self.a)

    def test_historial_admin_es_solo_lectura_y_respeta_el_alcance(self):
        historial = reverse("admin:gestion_historialrequerimiento_changelist")
        propio = reverse("admin:gestion_historialrequerimiento_change", args=[self.req_a.historial.get().pk])
        ajeno = reverse("admin:gestion_historialrequerimiento_change", args=[self.req_b.historial.get().pk])
        self.client.force_login(self.coordinador)
        pagina = self.client.get(historial)
        self.assertContains(pagina, self.req_a.asunto)
        self.assertNotContains(pagina, self.req_b.asunto)
        self.assertEqual(self.client.get(propio).status_code, 200)
        self.assertNotContains(self.client.get(ajeno, follow=True), self.req_b.asunto)
        self.client.force_login(self.superusuario)
        self.assertEqual(self.client.post(propio, {"estado_nuevo": "RESUELTO"}).status_code, 403)
        alta = reverse("admin:gestion_historialrequerimiento_add")
        borrado = reverse("admin:gestion_historialrequerimiento_delete", args=[self.req_a.historial.get().pk])
        self.assertEqual(self.client.get(alta).status_code, 403)
        self.assertEqual(self.client.get(borrado).status_code, 403)


class TrazabilidadTests(TestCase):
    def setUp(self):
        self.sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        self.responsable = get_user_model().objects.create_user(
            username="agente_prueba", is_staff=True, is_superuser=True,
        )
        self.payload = {
            "type": "Consulta", "establishment": self.sede.nombre, "category": "Tiempo de espera",
            "subject": "Solicitud ficticia", "description": "Texto de prueba.",
        }

    def alta(self):
        response = self.client.post(reverse("api_requerimientos"), self.payload, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.codigo_privado = response.json()["trackingCode"]
        return Requerimiento.objects.get(pk=response.json()["id"])

    def test_creacion_y_cambios_efectivos_con_resolucion_y_reapertura(self):
        registro = self.alta()
        creacion = registro.historial.get()
        self.assertEqual(creacion.accion, HistorialRequerimiento.Accion.CREACION)
        self.assertIsNone(creacion.responsable)
        self.assertIsNone(creacion.estado_anterior)
        self.assertEqual(creacion.estado_nuevo, "PENDIENTE")
        self.client.force_login(self.responsable)
        url = reverse("api_cambiar_estado", args=[registro.pk])
        for estado in ("RESUELTO", "RESUELTO", "EN_PROCESO", "RESUELTO"):
            cambiar_estado_requerimiento(registro.pk, estado, self.responsable)
            registro.refresh_from_db()
            if estado == "RESUELTO":
                self.assertEqual(registro.resuelto_en, registro.historial.last().fecha)
            else:
                self.assertIsNone(registro.resuelto_en)
        self.assertEqual(list(registro.historial.values_list("estado_anterior", "estado_nuevo")), [
            (None, "PENDIENTE"), ("PENDIENTE", "RESUELTO"),
            ("RESUELTO", "EN_PROCESO"), ("EN_PROCESO", "RESUELTO"),
        ])
        self.assertEqual(registro.historial.last().responsable, self.responsable)
        folio = f"PLC-{registro.pk:04d}"
        detalle = self.client.get(reverse("api_detalle_requerimiento", args=[folio])).json()
        self.assertEqual([item["actor"] for item in detalle["history"]], [None] + [self.responsable.username] * 3)
        self.assertEqual(detalle["resolvedAt"], registro.resuelto_en.isoformat())
        respuesta_publica = Client().post(reverse("api_seguimiento"), {"folio": folio, "codigo": self.codigo_privado}).json()
        self.assertEqual(set(respuesta_publica), {"code", "status", "createdDate"})

    def test_admin_cambia_estado_sin_pedir_identidad_en_alta_publica(self):
        registro = self.alta()
        self.client.force_login(self.responsable)
        url = reverse("admin:gestion_requerimiento_change", args=[registro.pk])
        data = {
            "nombre_ciudadano": "", "rut_ciudadano": "", "correo_ciudadano": "",
            "establecimiento": registro.establecimiento_id, "asunto": registro.asunto,
            "descripcion": registro.descripcion, "estado": "RESUELTO", "_save": "Guardar",
        }
        self.assertEqual(self.client.post(url, data).status_code, 302)
        registro.refresh_from_db()
        self.assertEqual(registro.estado, "PENDIENTE")
        self.assertEqual(registro.historial.count(), 1)
        self.assertIsNone(registro.resuelto_en)
        self.assertEqual(self.client.post(url, {**data, "asunto": "Otro asunto"}).status_code, 302)
        registro.refresh_from_db()
        self.assertEqual(registro.asunto, "Otro asunto")
        self.assertEqual(registro.historial.count(), 1)

    def test_fallo_al_guardar_historial_revierte_alta_y_cambio(self):
        registro = self.alta()
        datos = Requerimiento(establecimiento=self.sede, establecimiento_original=self.sede.nombre, asunto="Ficticio")
        with patch.object(HistorialRequerimiento.objects, "create", side_effect=IntegrityError("fallo simulado")):
            with self.assertRaises(IntegrityError):
                guardar_requerimiento(datos)
            with self.assertRaises(IntegrityError):
                cambiar_estado_requerimiento(registro.pk, "RESUELTO", self.responsable)
        self.assertFalse(Requerimiento.objects.filter(asunto="Ficticio").exists())
        registro.refresh_from_db()
        self.assertEqual(registro.estado, "PENDIENTE")
        self.assertIsNone(registro.resuelto_en)
        self.assertEqual(registro.historial.count(), 1)

    def test_restricciones_de_integridad_del_historial(self):
        registro = self.alta()
        with self.assertRaises(ProtectedError):
            registro.delete()
        for datos in (
            {"accion": "CREACION", "estado_anterior": None},
            {"accion": "CAMBIO_ESTADO", "estado_anterior": "PENDIENTE"},
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                HistorialRequerimiento.objects.create(
                    requerimiento=registro, estado_nuevo="PENDIENTE", **datos,
                )


class CalendarioPlazosTests(SimpleTestCase):
    @override_settings(OIRS_PLAZO_DIAS_HABILES=2, OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES=1)
    def test_fin_de_semana_feriado_y_cambio_de_mes_y_anio(self):
        calendario = CalendarioPlazos([date(2027, 1, 1)], hoy=date(2027, 1, 4))
        self.assertEqual(calendario.limite(date(2026, 12, 31)), date(2027, 1, 5))
        self.assertEqual(calendario.limite(date(2027, 1, 2)), date(2027, 1, 5))
        self.assertEqual(calendario.limite(date(2026, 11, 30)), date(2026, 12, 2))

    @override_settings(OIRS_PLAZO_DIAS_HABILES=5, OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES=3)
    def test_umbrales_fecha_limite_y_vencimiento(self):
        creacion = datetime.fromisoformat("2026-11-16T12:00:00-03:00")
        for hoy, estado, restantes in (
            (date(2026, 11, 17), SituacionPlazo.DENTRO, 4),
            (date(2026, 11, 18), SituacionPlazo.PROXIMO, 3),
            (date(2026, 11, 21), SituacionPlazo.PROXIMO, 1),
            (date(2026, 11, 23), SituacionPlazo.PROXIMO, 0),
            (date(2026, 11, 24), SituacionPlazo.VENCIDO, None),
        ):
            with self.subTest(hoy=hoy):
                calendario = CalendarioPlazos([], hoy=hoy)
                self.assertEqual(calendario.situacion(creacion, "PENDIENTE", None), (
                    date(2026, 11, 23), estado, restantes,
                ))

    @override_settings(OIRS_PLAZO_DIAS_HABILES=1, OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES=0)
    def test_resolucion_compara_fechas_de_santiago_y_rechaza_falta_de_evidencia(self):
        calendario = CalendarioPlazos([], hoy=date(2026, 11, 25))
        creacion = datetime.fromisoformat("2026-11-17T01:00:00+00:00")
        for resolucion, estado in (
            (datetime.fromisoformat("2026-11-18T02:59:00+00:00"), SituacionPlazo.RESUELTO_DENTRO),
            (datetime.fromisoformat("2026-11-18T03:00:00+00:00"), SituacionPlazo.RESUELTO_FUERA),
            (datetime.fromisoformat("2026-11-15T12:00:00-03:00"), SituacionPlazo.INDETERMINADO),
            (None, SituacionPlazo.INDETERMINADO),
        ):
            with self.subTest(resolucion=resolucion):
                self.assertEqual(calendario.situacion(creacion, "RESUELTO", resolucion), (
                    date(2026, 11, 17), estado, None,
                ))
        self.assertEqual(calendario.situacion(None, "RESUELTO", None), (
            None, SituacionPlazo.INDETERMINADO, None,
        ))


@override_settings(OIRS_PLAZO_DIAS_HABILES=2, OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES=1)
class PlazosIntegracionTests(TestCase):
    def setUp(self):
        self.sede = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        self.user = get_user_model().objects.create_user(username="prueba_plazos", is_staff=True, is_superuser=True)
        self.client.force_login(self.user)
        self.creacion = datetime.fromisoformat("2026-11-20T12:00:00-03:00")
        Feriado.objects.create(fecha=date(2026, 11, 23), nombre="Feriado ficticio de prueba")

    def requerimiento(self, estado="PENDIENTE", resuelto_en=None):
        registro = Requerimiento.objects.create(
            establecimiento=self.sede, establecimiento_original=self.sede.nombre,
            asunto="Prueba de plazos", estado=estado, resuelto_en=resuelto_en,
            etapa="RESPONDIDO" if resuelto_en else "",
        )
        Requerimiento.objects.filter(pk=registro.pk).update(creado_en=self.creacion)
        registro.refresh_from_db()
        return registro

    def test_filtro_detalle_e_indicador_con_resueltos_indeterminados(self):
        vencido = self.requerimiento()
        self.requerimiento("RESUELTO")
        self.requerimiento("RESUELTO", datetime.fromisoformat("2026-11-25T23:59:00-03:00"))
        self.requerimiento("RESUELTO", datetime.fromisoformat("2026-11-26T00:00:00-03:00"))
        hoy = datetime.fromisoformat("2026-11-26T10:00:00-03:00")
        with patch("gestion.plazos.timezone.now", return_value=hoy):
            url = reverse("api_requerimientos")
            lista = self.client.get(url, {"situacion_plazo": "VENCIDO"}).json()
            self.assertEqual(len(lista["requests"]), 1)
            folio = f"PLC-{vencido.pk:04d}"
            self.assertEqual(lista["requests"][0]["code"], folio)
            detalle = self.client.get(reverse("api_detalle_requerimiento", args=[folio])).json()
            self.assertEqual(detalle["plazo"], lista["requests"][0]["plazo"])
            self.assertEqual(detalle["plazo"]["fecha_limite"], "2026-11-25")
            self.assertEqual(self.client.get(url, {"situacion_plazo": "invalido"}).status_code, 400)
            indicadores = self.client.get(reverse("api_indicadores")).json()["plazos"]
            self.assertEqual(indicadores["porcentaje_cumplimiento"], 50)
            self.assertEqual(
                {item["codigo"]: item["total"] for item in indicadores["por_situacion"]},
                {"DENTRO": 0, "PROXIMO": 0, "VENCIDO": 1, "RESUELTO_DENTRO": 1, "RESUELTO_FUERA": 1, "INDETERMINADO": 1},
            )

    def test_reapertura_conserva_limite_y_reclasifica_como_vencido(self):
        registro = self.requerimiento()
        resuelto = datetime.fromisoformat("2026-11-25T12:00:00-03:00")
        reabierto = datetime.fromisoformat("2026-11-26T12:00:00-03:00")
        with patch("gestion.servicios.timezone.now", return_value=resuelto):
            cambiar_estado_requerimiento(registro.pk, "RESUELTO", self.user)
        with patch("gestion.servicios.timezone.now", return_value=reabierto):
            cambiar_estado_requerimiento(registro.pk, "EN_PROCESO", self.user)
        calendario = CalendarioPlazos([date(2026, 11, 23)], hoy=date(2026, 11, 26))
        registro.refresh_from_db()
        self.assertIsNone(registro.resuelto_en)
        self.assertEqual(calendario.resumen(registro)["codigo"], "VENCIDO")
        self.assertEqual(calendario.resumen(registro)["fecha_limite"], "2026-11-25")
        self.assertEqual(registro.historial.get(estado_nuevo="RESUELTO").fecha, resuelto)

    def test_admin_gestiona_feriados_y_fecha_es_unica(self):
        self.assertEqual(self.client.get(reverse("admin:gestion_feriado_changelist")).status_code, 200)
        add = reverse("admin:gestion_feriado_add")
        self.assertEqual(self.client.post(add, {"fecha": "2026-11-24", "nombre": "Fecha ficticia"}).status_code, 302)
        self.assertTrue(Feriado.objects.filter(fecha=date(2026, 11, 24)).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Feriado.objects.create(fecha=date(2026, 11, 24), nombre="Duplicado")


@override_settings(OIRS_PLAZO_DIAS_HABILES=2, OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES=1)
class NotificacionesInternasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_roles_oirs", stdout=StringIO())
        usuarios = get_user_model().objects
        cls.global_oirs = usuarios.create_user(username="prueba_global", is_superuser=True, is_staff=True)
        cls.local = usuarios.create_user(username="prueba_local")
        cls.ajeno = usuarios.create_user(username="prueba_ajena")
        cls.inactivo = usuarios.create_user(username="prueba_inactiva", is_active=False)
        cls.sin_asignacion = usuarios.create_user(username="prueba_sin_asignacion")
        cls.a = Establecimiento.objects.get(nombre="CESFAM Pulmahue")
        cls.b = Establecimiento.objects.get(nombre="CESFAM Padre Las Casas")
        grupo = Group.objects.get(name=COORDINACION_ESTABLECIMIENTO)
        for user in (cls.local, cls.ajeno, cls.inactivo, cls.sin_asignacion):
            user.groups.add(grupo)
        cls.ajeno.groups.add(Group.objects.get(name=ADMINISTRADOR))
        AsignacionEstablecimiento.objects.create(usuario=cls.local, establecimiento=cls.a)
        AsignacionEstablecimiento.objects.create(usuario=cls.inactivo, establecimiento=cls.a)
        AsignacionEstablecimiento.objects.create(usuario=cls.ajeno, establecimiento=cls.b)

    def alta(self):
        respuesta = self.client.post(reverse("api_requerimientos"), {
            "type": "Consulta", "establishment": self.a.nombre, "category": "Tiempo de espera",
            "subject": "Asunto que no debe aparecer en notificaciones", "description": "Datos de prueba",
        }, content_type="application/json")
        self.assertEqual(respuesta.status_code, 201)
        return Requerimiento.objects.get(pk=respuesta.json()["id"])

    def test_alta_crea_notificaciones_solo_para_destinatarios_autorizados(self):
        registro = self.alta()
        notificaciones = NotificacionInterna.objects.filter(requerimiento=registro)
        self.assertEqual(set(notificaciones.values_list("destinatario_id", "tipo")), {
            (self.local.pk, "NUEVO"), (self.global_oirs.pk, "NUEVO"),
        })
        self.assertEqual(notificar_requerimiento(registro, "NUEVO", alcances_destinatarios()), 0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            NotificacionInterna.objects.create(destinatario=self.local, requerimiento=registro, tipo="NUEVO")

    def test_comando_detecta_plazos_vigentes_y_repetirlo_no_duplica(self):
        registro = self.alta()
        cerrado = self.alta()
        cambiar_estado_requerimiento(cerrado.pk, "RESUELTO", self.global_oirs)
        inicio = timezone.localdate(registro.creado_en, SANTIAGO)
        limite = CalendarioPlazos([]).limite(inicio)
        for hoy, tipo in ((limite, "PROXIMO"), (limite + timedelta(days=1), "VENCIDO")):
            calendario = CalendarioPlazos([], hoy=hoy)
            with patch("gestion.management.commands.generar_alertas_plazo.CalendarioPlazos.desde_base", return_value=calendario):
                primera = StringIO()
                call_command("generar_alertas_plazo", stdout=primera)
                self.assertIn("Notificaciones nuevas: 2.", primera.getvalue())
                repetida = StringIO()
                call_command("generar_alertas_plazo", requerimiento=registro.pk, stdout=repetida)
                self.assertIn("Notificaciones nuevas: 0.", repetida.getvalue())
            self.assertEqual(NotificacionInterna.objects.filter(requerimiento=registro, tipo=tipo).count(), 2)
            self.assertFalse(NotificacionInterna.objects.filter(requerimiento=cerrado, tipo=tipo).exists())

    def test_lectura_independiente_con_csrf_y_contrato_minimo(self):
        registro = self.alta()
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.local)
        lista = reverse("api_notificaciones")
        pagina = self.client.get(reverse("inicio"))
        self.assertContains(pagina, 'id="unread-notifications"')
        token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', pagina.content)[1].decode()
        response = self.client.get(lista)
        datos = response.json()
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(datos["no_leidas"], 1)
        item = datos["notificaciones"][0]
        self.assertEqual(set(item), {"folio", "tipo", "etiqueta", "creado_en", "leida", "detalle_url", "lectura_url"})
        self.assertEqual(self.client.get(item["detalle_url"]).status_code, 200)
        otra = NotificacionInterna.objects.get(destinatario=self.global_oirs, requerimiento=registro)
        ajena = reverse("api_notificacion_leida", args=[otra.pk])
        self.assertEqual(self.client.post(ajena, HTTP_X_CSRFTOKEN=token).status_code, 404)
        self.assertEqual(self.client.post(item["lectura_url"]).status_code, 403)
        for _ in range(2):
            self.assertEqual(self.client.post(item["lectura_url"], HTTP_X_CSRFTOKEN=token).status_code, 200)
        self.assertEqual(self.client.get(lista, {"resumen": 1}).json(), {"no_leidas": 0})
        self.assertTrue(self.client.get(lista).json()["notificaciones"][0]["leida"])
        otra.refresh_from_db()
        self.assertIsNone(otra.leida_en)

    def test_al_perder_alcance_tampoco_se_puede_marcar_una_notificacion_previa(self):
        registro = self.alta()
        alerta = NotificacionInterna.objects.get(requerimiento=registro, destinatario=self.local)
        self.client.force_login(self.local)
        AsignacionEstablecimiento.objects.filter(usuario=self.local, establecimiento=self.a).delete()
        AsignacionEstablecimiento.objects.create(usuario=self.local, establecimiento=self.b)
        lista = reverse("api_notificaciones")
        self.assertEqual(self.client.get(lista).json(), {"no_leidas": 0, "notificaciones": []})
        self.assertEqual(self.client.post(reverse("api_notificacion_leida", args=[alerta.pk])).status_code, 404)
        alerta.refresh_from_db()
        self.assertIsNone(alerta.leida_en)
        AsignacionEstablecimiento.objects.filter(usuario=self.local).delete()
        self.assertEqual(self.client.get(lista).status_code, 403)

    def test_rutas_denegadas_a_visitante_y_cuenta_sin_alcance(self):
        lista = reverse("api_notificaciones")
        self.assertEqual(self.client.get(lista).status_code, 401)
        self.assertNotContains(self.client.get(reverse("inicio")), 'id="unread-notifications"')
        self.client.force_login(self.sin_asignacion)
        self.assertEqual(self.client.get(lista, {"resumen": 1}).status_code, 403)
        self.assertNotContains(self.client.get(reverse("inicio")), 'id="unread-notifications"')

# Create your tests here.
