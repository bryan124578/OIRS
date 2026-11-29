import re
from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse


@override_settings(
    OIRS_LIMITE_POST_POR_MINUTO=2,
    CACHES={"default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "oirs-pruebas-seguridad",
    }},
)
class ProteccionPublicaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)
        portada = self.client.get(reverse("inicio"))
        self.token = re.search(rb'name="csrfmiddlewaretoken" value="([^"]+)"', portada.content)[1].decode()

    def test_cuotas_independientes_y_forwarded_for_no_cambia_la_identidad(self):
        for ruta in ("api_requerimientos", "api_encuestas"):
            url = reverse(ruta)
            for _ in range(2):
                self.assertEqual(self.client.post(
                    url, {}, content_type="application/json", HTTP_X_CSRFTOKEN=self.token,
                ).status_code, 400)
            respuesta = self.client.post(
                url, {}, content_type="application/json", HTTP_X_CSRFTOKEN=self.token,
                HTTP_X_FORWARDED_FOR="192.0.2.17",
            )
            self.assertEqual(respuesta.status_code, 429)
            self.assertEqual(respuesta.headers["Retry-After"], "60")
            self.assertIn("no-store", respuesta.headers["Cache-Control"])

    def test_acceso_oirs_y_admin_comparten_cuota(self):
        for ruta in ("oirs_auth:acceso", "admin:login"):
            self.assertEqual(self.client.post(reverse(ruta), {}, HTTP_X_CSRFTOKEN=self.token).status_code, 200)
        self.assertEqual(self.client.post(
            reverse("oirs_auth:acceso"), {}, HTTP_X_CSRFTOKEN=self.token,
        ).status_code, 429)

    def test_limite_de_cuerpo_y_validacion_de_unicode_antes_de_crear(self):
        url = reverse("api_requerimientos")
        with patch("gestion.views.guardar_requerimiento") as guardar:
            grande = self.client.post(
                url, {"subject": "a" * 16_384}, content_type="application/json", HTTP_X_CSRFTOKEN=self.token,
            )
            self.assertEqual(grande.status_code, 413)
            invalido = self.client.post(
                url, {"subject": "\ud800"}, content_type="application/json", HTTP_X_CSRFTOKEN=self.token,
            )
            self.assertEqual(invalido.status_code, 400)
        guardar.assert_not_called()

    def test_rechazo_csrf_precede_a_la_cuota(self):
        url = reverse("api_encuestas")
        for _ in range(3):
            self.assertEqual(self.client.post(url, {}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.post(
            url, {}, content_type="application/json", HTTP_X_CSRFTOKEN=self.token,
        ).status_code, 400)

    def test_limite_multipart_antes_de_interpretar_formulario(self):
        ruta = reverse("api_requerimientos")
        respuesta = self.client.post(
            ruta, b"x" * (3 * 1024 * 1024 + 1), content_type="multipart/form-data; boundary=oirs-test",
        )
        self.assertEqual(respuesta.status_code, 413)
