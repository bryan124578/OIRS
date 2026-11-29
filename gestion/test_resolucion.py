from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import AdjuntoPrivado, AsignacionEstablecimiento, ComunicacionResolucion, Establecimiento, GestionInterna, Requerimiento
from .roles import COORDINACION_DSM, COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO
from .seguimiento import emitir_codigo


class CicloResolucionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_roles_oirs", stdout=StringIO())
        a, b = (Establecimiento.objects.get(nombre=n) for n in ("CESFAM Pulmahue", "CESFAM Padre Las Casas"))
        usuarios = get_user_model().objects
        cls.autor = usuarios.create_user(username="redactor_ficticio")
        cls.director = usuarios.create_user(username="director_ficticio")
        cls.ajeno = usuarios.create_user(username="director_otra_sede")
        cls.dsm = usuarios.create_user(username="dsm_ficticio")
        cls.dsm.groups.add(Group.objects.get(name=COORDINACION_DSM))
        cls.destino = b
        for persona, roles, sede in (
            (cls.autor, (COORDINACION_ESTABLECIMIENTO, DIRECCION_ESTABLECIMIENTO), a),
            (cls.director, (DIRECCION_ESTABLECIMIENTO,), a),
            (cls.ajeno, (DIRECCION_ESTABLECIMIENTO,), b),
        ):
            persona.groups.set(Group.objects.filter(name__in=roles))
            AsignacionEstablecimiento.objects.create(usuario=persona, establecimiento=sede)
        cls.codigo, huella = emitir_codigo()
        cls.req = Requerimiento.objects.create(
            establecimiento=a, asunto="Asunto ficticio", correo_ciudadano="ficticio@example.invalid", correo_verificado=True,
            responsable_gestion=cls.autor, etapa="REVISION", seguimiento_hash=huella,
        )
        GestionInterna.objects.create(
            requerimiento=cls.req, autor=cls.autor, tipo="INVESTIGACION",
            descripcion="Antecedentes ficticios", accion="Revisar", resultado="Verificado",
        )

    def operar(self, persona, accion, status, **campos):
        self.client.force_login(persona)
        resultado = self.client.post(reverse("api_resolucion", args=[self.req.pk]),
                                   {"accion": accion, **campos}, content_type="application/json")
        self.assertEqual(resultado.status_code, status, resultado.content)

    def borrador(self, respuesta):
        self.operar(self.autor, "borrador", 201, investigacion="Investigación ficticia",
                    antecedentes="Antecedentes", acciones="Acciones", resultado="Solucionado",
                    respuesta=respuesta, medio="CORREO")
        self.operar(self.autor, "enviar_revision", 201)

    def seguimiento(self):
        return self.client.post(reverse("api_seguimiento"), {
            "folio": f"PLC-{self.req.pk:04d}", "codigo": self.codigo,
        }).json()

    def test_delegacion_limitada_a_encargados_de_la_sede(self):
        destino = get_user_model().objects.create_user(username="encargado_ficticio")
        destino.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO))
        AsignacionEstablecimiento.objects.create(usuario=destino, establecimiento=self.req.establecimiento)
        ruta = reverse("api_operar_requerimiento", args=[self.req.pk, "delegar"])
        datos = {"destino": destino.pk, "motivo": "Redistribución ficticia"}
        self.client.force_login(self.ajeno)
        self.assertEqual(self.client.post(ruta, datos, content_type="application/json").status_code, 404)
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(ruta, {**datos, "destino": self.ajeno.pk}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(ruta, datos, content_type="application/json").status_code, 201)
        self.req.refresh_from_db()
        self.assertEqual(self.req.responsable_gestion, destino)
        self.assertTrue(self.req.gestiones.filter(autor=self.director, descripcion=datos["motivo"]).exists())

    def test_superusuario_supervisa_y_coordina_sin_aprobar_ni_cerrar_por_rol_tecnico(self):
        self.dsm.is_superuser = True
        self.dsm.save(update_fields=["is_superuser"])
        self.dsm.groups.set([Group.objects.get(name=DIRECCION_ESTABLECIMIENTO)])
        self.client.force_login(self.dsm)
        detalle = reverse("api_detalle_requerimiento", args=[f"PLC-{self.req.pk:04d}"])
        respuesta = self.client.get(detalle).json()
        self.assertIn("delegacion", respuesta)
        self.assertIn("reasignar", respuesta["resolucion"]["acciones"])
        self.operar(self.dsm, "aprobar", 403)
        self.operar(self.dsm, "cerrar", 403)
        self.operar(self.dsm, "reasignar", 201, destino=str(self.destino.pk), motivo="Derivación ficticia")
        destino = get_user_model().objects.create_user(username="encargado_destino_supervision")
        destino.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO))
        AsignacionEstablecimiento.objects.create(usuario=destino, establecimiento=self.destino)
        ruta = self.client.get(detalle).json()["delegacion"]["url"]
        self.assertEqual(self.client.post(ruta, {"destino": destino.pk, "motivo": "Asignación ficticia"},
                                          content_type="application/json").status_code, 201)
        Requerimiento.objects.filter(pk=self.req.pk).update(etapa="CERRADO", estado="RESUELTO")
        self.operar(self.dsm, "reabrir", 400)
        self.operar(self.dsm, "reabrir", 201, motivo="Antecedentes nuevos ficticios")
        self.assertIn("Antecedentes nuevos", self.req.eventos_resolucion.last().detalle)
        for pagina, args in (("cuentas_oirs", []), ("catalogo_oirs", ["establecimientos"])):
            self.assertEqual(self.client.get(reverse(pagina, args=args)).status_code, 200)

    def test_reabre_resuelto_historico_con_motivo_y_protege_fecha_anterior(self):
        fecha = timezone.now()
        Requerimiento.objects.filter(pk=self.req.pk).update(etapa="", estado="RESUELTO", resuelto_en=fecha)
        self.operar(self.ajeno, "reabrir", 404, motivo="Solicitud ficticia")
        self.autor.groups.remove(Group.objects.get(name=DIRECCION_ESTABLECIMIENTO))
        self.operar(self.autor, "reabrir", 403, motivo="Solicitud ficticia")
        self.operar(self.director, "reabrir", 400)
        self.operar(self.director, "reabrir", 201, motivo="Nuevos antecedentes")
        self.req.refresh_from_db()
        self.assertEqual(self.req.estado, "EN_PROCESO")
        self.assertIsNone(self.req.resuelto_en)
        self.assertIn(fecha.isoformat(), self.req.eventos_resolucion.last().detalle)
        self.assertFalse(self.req.respuestas.exists())

    def test_sustituye_responsable_sin_acceso_y_conserva_evidencia_para_cierre(self):
        self.borrador("Respuesta ficticia")
        self.operar(self.director, "aprobar", 201)
        self.operar(self.autor, "comunicar", 201, medio="PRESENCIAL", resultado="EFECTIVA",
                    evidencia="Acta ficticia")
        AsignacionEstablecimiento.objects.filter(usuario=self.autor).delete()
        destino = get_user_model().objects.create_user(username="reemplazo_ficticio")
        destino.groups.add(Group.objects.get(name=COORDINACION_ESTABLECIMIENTO))
        AsignacionEstablecimiento.objects.create(usuario=destino, establecimiento=self.req.establecimiento)
        self.client.force_login(self.director)
        ruta = reverse("api_operar_requerimiento", args=[self.req.pk, "delegar"])
        datos = {"destino": destino.pk, "motivo": "El responsable anterior perdió acceso"}
        self.assertEqual(self.client.post(ruta, datos, content_type="application/json").status_code, 201)
        self.req.refresh_from_db()
        self.assertEqual(self.req.etapa, "RESPONDIDO")
        self.operar(destino, "cerrar", 201)

    def test_registro_presencial_identifica_funcionario_y_sede(self):
        ruta = reverse("api_registro_presencial")
        datos = {"type": "Consulta", "establishment": self.req.establecimiento.nombre,
                 "category": "Tiempo de espera", "subject": "Atención ficticia", "description": "Registro de prueba",
                 "nombres": "Persona", "apellidos": "Ficticia", "tipo_documento": "ALTERNATIVO",
                 "documento": "FICTICIO-0007", "medio": "PRESENCIAL"}
        self.assertEqual(self.client.post(ruta, datos, content_type="application/json").status_code, 401)
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(ruta, datos, content_type="application/json").status_code, 403)
        self.client.force_login(self.autor)
        self.assertEqual(self.client.post(ruta, {**datos, "establishment": self.destino.nombre},
                                          content_type="application/json").status_code, 404)
        resultado = self.client.post(ruta, datos, content_type="application/json")
        self.assertEqual(resultado.status_code, 201, resultado.content)
        registro = Requerimiento.objects.get(pk=resultado.json()["id"])
        self.assertEqual(registro.establecimiento, self.req.establecimiento)
        self.assertEqual(registro.historial.get().responsable, self.autor)
        self.assertIn("Canal: Atención presencial", registro.descripcion)

    def test_adjunto_gestion_descarga_segun_alcance_y_revocacion(self):
        ruta = reverse("subir_adjunto", args=[self.req.pk])
        movimiento = self.req.gestiones.get()
        self.client.force_login(self.autor)
        for nombre, binario, esperado in (("nota.svg", b"<svg>", 400), ("nota.pdf", b"texto", 400),
                                          ("nota.pdf", b"%PDF-1.4\n", 201)):
            respuesta = self.client.post(ruta, {"archivo": SimpleUploadedFile(nombre, binario),
                                               "origen": "gestion", "destino": movimiento.pk})
            self.assertEqual(respuesta.status_code, esperado)
        adjunto = AdjuntoPrivado.objects.get()
        self.assertEqual(adjunto.gestion, movimiento)
        ruta = reverse("descargar_adjunto", args=[adjunto.pk])
        self.client.force_login(self.director)
        respuesta = self.client.get(ruta)
        self.assertEqual(respuesta.content, b"%PDF-1.4\n")
        self.assertIn("attachment", respuesta["Content-Disposition"])
        self.assertIn("no-store", respuesta["Cache-Control"])
        self.assertNotIn("adjuntos", self.seguimiento())
        AsignacionEstablecimiento.objects.filter(usuario=self.director).delete()
        self.assertEqual(self.client.get(ruta).status_code, 404)
        self.client.force_login(self.ajeno)
        self.assertEqual(self.client.get(ruta).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(ruta).status_code, 404)

    def test_devuelve_corrige_aprueba_comunica_cierra_y_reabre(self):
        self.operar(self.autor, "cerrar", 403)
        self.borrador("Versión inicial")
        self.operar(self.autor, "aprobar", 403)
        self.operar(self.ajeno, "aprobar", 404)
        self.operar(self.director, "devolver", 400)
        self.operar(self.director, "devolver", 201, observaciones="Completar evidencia interna")
        self.borrador("Respuesta corregida")
        self.operar(self.director, "aprobar", 201)
        self.assertNotIn("respuesta", self.seguimiento())
        self.operar(self.autor, "borrador", 403)
        self.operar(self.autor, "comunicar", 400, medio="CORREO", resultado="EFECTIVA")
        self.operar(self.autor, "comunicar", 201, medio="TELEFONO", resultado="FALLIDA")
        self.operar(self.autor, "cerrar", 403)
        self.operar(self.autor, "comunicar", 201, medio="PRESENCIAL", resultado="EFECTIVA",
                    evidencia="Acta ficticia de recepción", publicar=True)
        comunicacion = ComunicacionResolucion.objects.get(resultado="EFECTIVA")
        ruta = reverse("subir_adjunto", args=[self.req.pk])
        archivo = {"archivo": SimpleUploadedFile("acta.pdf", b"%PDF-1.4\n"),
                   "origen": "comunicacion", "destino": comunicacion.pk}
        self.assertEqual(self.client.post(ruta, archivo).status_code, 201)
        self.assertEqual(AdjuntoPrivado.objects.get().comunicacion, comunicacion)
        self.operar(self.autor, "cerrar", 201)
        self.req.refresh_from_db()
        self.assertEqual(self.req.etapa, "CERRADO")
        self.assertIsNotNone(self.req.resuelto_en)
        publico = self.seguimiento()
        self.assertEqual(publico["respuesta"], "Respuesta corregida")
        self.assertNotIn("Completar evidencia interna", str(publico))
        self.operar(self.director, "reabrir", 400)
        self.operar(self.director, "reabrir", 201, motivo="Nuevos antecedentes ficticios")
        self.req.refresh_from_db()
        self.assertIsNone(self.req.resuelto_en)
        self.assertEqual(list(self.req.respuestas.order_by("version").values_list("situacion", flat=True)), ["DEVUELTA", "APROBADA"])
        self.assertNotIn("respuesta", self.seguimiento())
        self.assertEqual(self.req.eventos_resolucion.last().accion, "reabrir")

    def test_publicacion_y_cierre_notifican_sin_exponer_respuesta(self):
        self.borrador("Texto institucional ficticio reservado")
        self.operar(self.director, "aprobar", 201)
        with self.captureOnCommitCallbacks(execute=True):
            self.operar(self.autor, "comunicar", 201, medio="PRESENCIAL", resultado="EFECTIVA",
                        evidencia="Acta ficticia", publicar=True)
        with self.captureOnCommitCallbacks(execute=True):
            self.operar(self.autor, "cerrar", 201)
        self.assertEqual(len(mail.outbox), 2)
        for correo in mail.outbox:
            self.assertEqual(correo.to, [self.req.correo_ciudadano])
            self.assertNotIn("Texto institucional ficticio reservado", correo.body)
            self.assertNotIn(self.codigo, correo.body)
        self.assertIn("Cierre", mail.outbox[-1].subject)
        self.assertTrue(self.req.eventos_resolucion.filter(accion="correo_cierre_resultado", detalle="ACEPTADA").exists())

    def test_correo_fallido_reintentable_y_aceptacion_no_es_entrega(self):
        self.borrador("Respuesta con detalles internos que no se incluyen en correo")
        self.operar(self.director, "aprobar", 201)
        with patch("gestion.resolucion.send_mail", side_effect=OSError("detalle sensible ficticio")):
            with self.captureOnCommitCallbacks(execute=True):
                self.operar(self.autor, "correo", 201)
        fallida = ComunicacionResolucion.objects.get()
        self.assertEqual(fallida.resultado, "FALLIDA")
        self.assertNotIn("detalle sensible", str(list(self.req.eventos_resolucion.values_list("detalle", flat=True))))
        with self.captureOnCommitCallbacks(execute=True):
            self.operar(self.autor, "correo", 201)
        self.assertEqual(ComunicacionResolucion.objects.order_by("pk").last().resultado, "ACEPTADA")
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("detalles internos", mail.outbox[0].body)
        self.operar(self.autor, "correo", 409)
        self.operar(self.autor, "cerrar", 403)

    def test_reasignar_corta_acceso_y_exige_nueva_revision(self):
        self.borrador("Respuesta aprobada en la sede original")
        self.operar(self.director, "aprobar", 201)
        self.operar(self.director, "reasignar", 403, destino=str(self.destino.pk), motivo="Prueba")
        self.operar(self.dsm, "reasignar", 400, destino=str(self.destino.pk))
        self.operar(self.dsm, "reasignar", 201, destino=str(self.destino.pk), motivo="Cambio de competencia")
        registro = Requerimiento.objects.get(pk=self.req.pk)
        self.assertEqual(registro.etapa, "REVISION")
        self.assertIsNone(registro.responsable_gestion_id)
        self.assertEqual(registro.creado_en, self.req.creado_en)
        self.assertEqual(registro.respuestas.get().situacion, "APROBADA")
        self.operar(self.autor, "comunicar", 404, medio="PRESENCIAL", resultado="EFECTIVA", evidencia="Prueba")
        self.operar(self.ajeno, "aprobar", 403)
