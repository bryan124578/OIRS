from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import Feriado


class CatalogosOIRSTests(TestCase):
    def test_catalogo_protegido_con_csrf_y_registro_auditable(self):
        cliente = Client(enforce_csrf_checks=True)
        ruta = reverse("catalogo_oirs", args=["feriados"])
        self.assertEqual(cliente.get(ruta).status_code, 403)
        actor = get_user_model().objects.create_superuser(username="admin_catalogo_ficticio")
        cliente.force_login(actor)
        self.assertEqual(cliente.get(ruta).status_code, 200)
        datos = {"nombre": "Feriado ficticio", "fecha": "2099-01-15", "confirmar_recalculo": "on"}
        self.assertEqual(cliente.post(ruta, datos).status_code, 403)
        token = cliente.cookies["csrftoken"].value
        self.assertEqual(cliente.post(ruta, datos, HTTP_X_CSRFTOKEN=token).status_code, 302)
        feriado = Feriado.objects.get(nombre=datos["nombre"])
        self.assertTrue(LogEntry.objects.filter(user=actor, object_id=feriado.pk).exists())
        edicion = reverse("editar_catalogo_oirs", args=["feriados", feriado.pk])
        self.assertEqual(cliente.get(edicion).status_code, 200)
        self.assertEqual(cliente.post(edicion, {**datos, "nombre": "Editado"}, HTTP_X_CSRFTOKEN=token).status_code, 302)
        feriado.refresh_from_db()
        self.assertEqual(feriado.nombre, "Editado")
        self.assertEqual(LogEntry.objects.filter(user=actor, object_id=feriado.pk).count(), 2)
