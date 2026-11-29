import re
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Requerimiento
from .seguimiento import huella_codigo


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class CorreoCiudadanoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)
        self.client.get(reverse("inicio"))
        self.csrf = {"HTTP_X_CSRFTOKEN": self.client.cookies["csrftoken"].value}
        self.datos = {"type": "Consulta", "establishment": "CESFAM Pulmahue", "category": "Tiempo de espera",
                      "subject": "Solicitud ficticia", "description": "Sin datos sensibles",
                      "contact": "vecina@example.invalid"}

    def pedir_codigo(self):
        url = reverse("solicitar_codigo_correo")
        self.assertEqual(self.client.post(url, {"correo": self.datos["contact"]}, content_type="application/json").status_code, 403)
        respuesta = self.client.post(url, {"correo": self.datos["contact"]}, content_type="application/json", **self.csrf)
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(set(respuesta.json()), {"reto"})
        codigo = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body)[0]
        return {"retoCorreo": respuesta.json()["reto"], "codigoCorreo": codigo}

    def alta(self, **campos):
        return self.client.post(reverse("api_requerimientos"), {**self.datos, **campos},
                                content_type="application/json", **self.csrf)

    def test_confirmacion_despues_del_commit_y_solo_una_vez(self):
        verificacion = self.pedir_codigo()
        self.assertEqual(self.alta(**verificacion, contact="otra@example.invalid").status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.alta(**verificacion)
            self.assertEqual(respuesta.status_code, 201)
            self.assertEqual(len(mail.outbox), 1)
        datos = respuesta.json()
        req = Requerimiento.objects.get(pk=datos["id"])
        self.assertTrue(req.correo_verificado)
        self.assertEqual(req.seguimiento_hash, huella_codigo(datos["trackingCode"]))
        correo = mail.outbox[-1]
        self.assertEqual(correo.to, [self.datos["contact"]])
        self.assertIn(datos["trackingCode"], correo.body)
        self.assertIn(datos["code"], correo.body)
        self.assertIn(req.establecimiento.nombre, correo.body)
        self.assertNotIn(self.datos["description"], correo.body)
        self.assertEqual(self.alta(**verificacion).status_code, 400)
        self.assertEqual(Requerimiento.objects.count(), 1)

    def test_fallo_de_correo_conserva_el_expediente(self):
        verificacion = self.pedir_codigo()
        with patch("gestion.verificacion_correo.send_mail", side_effect=OSError("Error ficticio")):
            with self.captureOnCommitCallbacks(execute=True):
                respuesta = self.alta(**verificacion)
        self.assertEqual(respuesta.status_code, 201)
        self.assertTrue(Requerimiento.objects.filter(pk=respuesta.json()["id"]).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_direccion_no_verificada_no_recibe_el_codigo_privado(self):
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.alta()
        self.assertEqual(respuesta.status_code, 201)
        self.assertFalse(Requerimiento.objects.get(pk=respuesta.json()["id"]).correo_verificado)
        self.assertFalse(mail.outbox)
