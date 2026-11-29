from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Feriado(models.Model):
    fecha = models.DateField(unique=True)
    nombre = models.CharField(max_length=120)

    class Meta:
        ordering = ["fecha"]

    def __str__(self):
        return f"{self.fecha:%d-%m-%Y} · {self.nombre}"


class Establecimiento(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name_plural = "establecimientos"
        constraints = [
            models.CheckConstraint(condition=~models.Q(nombre=""), name="gestion_establecimiento_nombre_no_vacio"),
        ]

    def __str__(self):
        return self.nombre


class AsignacionEstablecimiento(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE)

    class Meta:
        verbose_name = "asignación de establecimiento"
        verbose_name_plural = "asignaciones de establecimientos"
        constraints = [
            models.UniqueConstraint(fields=["usuario", "establecimiento"], name="gestion_asignacion_usuario_est_unica"),
        ]

    def __str__(self):
        return f"{self.usuario} · {self.establecimiento}"


class CategoriaSolicitud(models.Model):
    nombre = models.CharField(max_length=120, unique=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ("nombre",)

    def __str__(self):
        return self.nombre


class SubcategoriaSolicitud(models.Model):
    categoria = models.ForeignKey(CategoriaSolicitud, on_delete=models.PROTECT, related_name="subcategorias")
    nombre = models.CharField(max_length=120)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ("categoria__nombre", "nombre")
        constraints = [models.UniqueConstraint(fields=("categoria", "nombre"), name="subcategoria_nombre_por_categoria")]

    def __str__(self):
        return f"{self.categoria} · {self.nombre}"


class PoliticaPlazo(models.Model):
    vigente_desde = models.DateTimeField(auto_now_add=True)
    dias_habiles = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(365)])
    umbral = models.PositiveSmallIntegerField(validators=[MaxValueValidator(365)])
    motivo = models.CharField(max_length=500)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)

    class Meta:
        ordering = ("-vigente_desde", "-pk")
        constraints = [models.CheckConstraint(
            condition=models.Q(dias_habiles__gte=1, dias_habiles__lte=365, umbral__lte=models.F("dias_habiles")),
            name="politica_plazo_parametros_validos",
        )]


class Requerimiento(models.Model):
    class Etapa(models.TextChoices):
        RECIBIDO = "RECIBIDO", "Recibido"
        REVISION = "REVISION", "En revisión"
        GESTION = "GESTION", "En gestión"
        APROBACION = "APROBACION", "Pendiente de aprobación"
        APROBADA = "APROBADA", "Respuesta aprobada"
        RESPONDIDO = "RESPONDIDO", "Respondido"
        CERRADO = "CERRADO", "Cerrado"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        EN_PROCESO = "EN_PROCESO", "En proceso"
        RESUELTO = "RESUELTO", "Resuelto"

    nombre_ciudadano = models.CharField(max_length=120)
    rut_ciudadano = models.CharField(max_length=20)
    correo_ciudadano = models.EmailField(blank=True)
    correo_verificado = models.BooleanField(default=False, editable=False)
    establecimiento_original = models.CharField(max_length=120, editable=False)
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.PROTECT, related_name="requerimientos")
    asunto = models.CharField(max_length=160)
    descripcion = models.TextField()
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    resuelto_en = models.DateTimeField(null=True, blank=True, editable=False)
    seguimiento_hash = models.CharField(max_length=64, blank=True, default="", editable=False)
    tipo_solicitud = models.CharField(max_length=20, blank=True, default="")
    categoria_solicitud = models.CharField(max_length=120, blank=True, default="")
    categoria_catalogo = models.ForeignKey(CategoriaSolicitud, on_delete=models.PROTECT, null=True, blank=True)
    subcategoria_catalogo = models.ForeignKey(SubcategoriaSolicitud, on_delete=models.PROTECT, null=True, blank=True)
    subcategoria_solicitud = models.CharField(max_length=120, blank=True, default="")
    responsable_gestion = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, editable=False)
    etapa = models.CharField(max_length=16, choices=Etapa.choices, blank=True, default="", editable=False)

    class Meta:
        ordering = ["-creado_en"]

    def __str__(self):
        return f"#{self.pk} - {self.asunto} ({self.get_estado_display()})"

    @property
    def estado_visible(self):
        return self.get_etapa_display() if self.etapa else self.get_estado_display()


class GestionInterna(models.Model):
    class Tipo(models.TextChoices):
        ASIGNACION = "ASIGNACION", "Responsabilidad asumida"
        REVISION = "REVISION", "Revisión de antecedentes"
        INVESTIGACION = "INVESTIGACION", "Investigación"
        COORDINACION = "COORDINACION", "Coordinación"
        CONTACTO = "CONTACTO", "Contacto"
        OTRA = "OTRA", "Otra gestión"

    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.PROTECT, related_name="gestiones")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    tipo = models.CharField(max_length=16, choices=Tipo.choices)
    descripcion = models.TextField(max_length=2000)
    accion = models.TextField(max_length=2000)
    resultado = models.TextField(max_length=2000)

    class Meta:
        ordering = ["fecha", "pk"]


class Solicitante(models.Model):
    class Documento(models.TextChoices):
        RUT = "RUT", "RUT chileno"
        ALTERNATIVO = "ALTERNATIVO", "Documento alternativo"

    class Medio(models.TextChoices):
        CORREO = "CORREO", "Correo electrónico"
        TELEFONO = "TELEFONO", "Teléfono"
        PRESENCIAL = "PRESENCIAL", "Atención presencial"
        CARTA = "CARTA", "Carta formal"

    requerimiento = models.OneToOneField(Requerimiento, on_delete=models.PROTECT, related_name="solicitante")
    nombres = models.CharField(max_length=80)
    apellidos = models.CharField(max_length=80)
    tipo_documento = models.CharField(max_length=12, choices=Documento.choices)
    documento = models.CharField(max_length=40)
    telefono = models.CharField(max_length=16, blank=True)
    medio = models.CharField(max_length=12, choices=Medio.choices)


class HistorialRequerimiento(models.Model):
    class Accion(models.TextChoices):
        CREACION = "CREACION", "Creación"
        CAMBIO_ESTADO = "CAMBIO_ESTADO", "Cambio de estado"

    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.PROTECT, related_name="historial")
    accion = models.CharField(max_length=20, choices=Accion.choices)
    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    fecha = models.DateTimeField(default=timezone.now)
    estado_anterior = models.CharField(max_length=20, choices=Requerimiento.Estado.choices, null=True, blank=True)
    estado_nuevo = models.CharField(max_length=20, choices=Requerimiento.Estado.choices)

    class Meta:
        ordering = ["fecha", "pk"]
        verbose_name_plural = "historial de requerimientos"
        constraints = [
            models.UniqueConstraint(
                fields=["requerimiento"], condition=models.Q(accion="CREACION"),
                name="gestion_historial_creacion_unica",
            ),
            models.CheckConstraint(
                condition=models.Q(accion="CREACION", estado_anterior__isnull=True) | (
                    models.Q(accion="CAMBIO_ESTADO", estado_anterior__isnull=False)
                    & ~models.Q(estado_anterior=models.F("estado_nuevo"))
                ),
                name="gestion_historial_movimiento_valido",
            ),
        ]

    def __str__(self):
        return f"PLC-{self.requerimiento_id:04d} · {self.get_accion_display()}"


class NotificacionInterna(models.Model):
    class Tipo(models.TextChoices):
        NUEVO = "NUEVO", "Nuevo requerimiento"
        PROXIMO = "PROXIMO", "Requerimiento próximo a vencer"
        VENCIDO = "VENCIDO", "Requerimiento vencido"
        REVISION = "REVISION", "Respuesta pendiente de revisión"
        SIN_REVISOR = "SIN_REVISOR", "Respuesta pendiente sin revisor autorizado"
        DEVUELTA = "DEVUELTA", "Respuesta devuelta"
        APROBADA = "APROBADA", "Respuesta aprobada"
        FALLO_CORREO = "FALLO_CORREO", "Falló el intento de correo"
        REAPERTURA = "REAPERTURA", "Solicitud reabierta"
        REASIGNACION = "REASIGNACION", "Solicitud reasignada"
        SIN_ENCARGADO = "SIN_ENCARG", "Solicitud sin encargado habilitado"
        ASIGNACION = "ASIGNACION", "Responsabilidad asignada"
        FALLO_COMUNICACION = "FALLO_COM", "Comunicación fallida"

    destinatario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.CASCADE)
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    creado_en = models.DateTimeField(auto_now_add=True)
    leida_en = models.DateTimeField(null=True, blank=True)
    evento = models.ForeignKey("EventoResolucion", null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        verbose_name_plural = "notificaciones internas"
        ordering = ["-creado_en", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["destinatario", "requerimiento", "tipo"],
                condition=models.Q(evento__isnull=True),
                name="gestion_notificacion_dest_req_tipo_unica",
            ),
            models.UniqueConstraint(fields=["destinatario", "evento"], name="gestion_notificacion_dest_evento_unico"),
        ]


class AvisoCorreoInterno(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        EN_ENVIO = "EN_ENVIO", "En envío"
        ACEPTADO = "ACEPTADO", "Aceptado por el backend"
        FALLIDO = "FALLIDO", "Fallido"
        CANCELADO = "CANCELADO", "Cancelado"

    notificacion = models.OneToOneField(NotificacionInterna, on_delete=models.PROTECT)
    destinatario = models.EmailField()
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE)
    intentos = models.PositiveSmallIntegerField(default=0)
    creado_en = models.DateTimeField(auto_now_add=True)
    procesado_en = models.DateTimeField(null=True, blank=True)


class RespuestaInstitucional(models.Model):
    class Situacion(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        PENDIENTE = "PENDIENTE", "En revisión"
        DEVUELTA = "DEVUELTA", "Devuelta"
        APROBADA = "APROBADA", "Aprobada"

    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.PROTECT, related_name="respuestas")
    version = models.PositiveIntegerField()
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    situacion = models.CharField(max_length=12, choices=Situacion.choices, default=Situacion.BORRADOR)
    contenido = models.JSONField()
    creada_en = models.DateTimeField(auto_now_add=True)
    enviada_en = models.DateTimeField(null=True)
    revisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+", null=True)
    revisada_en = models.DateTimeField(null=True)
    observaciones = models.TextField(blank=True)

    class Meta:
        permissions = [("review_respuesta_municipal", "Puede revisar respuestas municipales")]
        constraints = [
            models.UniqueConstraint(fields=["requerimiento", "version"], name="gestion_respuesta_version_unica"),
            models.CheckConstraint(
                condition=models.Q(revisor__isnull=True) | ~models.Q(revisor=models.F("autor")),
                name="gestion_respuesta_sin_autoaprobacion",
            ),
        ]


class EventoResolucion(models.Model):
    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.PROTECT, related_name="eventos_resolucion")
    respuesta = models.ForeignKey(RespuestaInstitucional, null=True, on_delete=models.PROTECT)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    accion = models.CharField(max_length=24)
    detalle = models.TextField(blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha", "pk"]


class ComunicacionResolucion(models.Model):
    class Resultado(models.TextChoices):
        INTENTO = "INTENTO", "Intento"
        EFECTIVA = "EFECTIVA", "Efectiva"
        FALLIDA = "FALLIDA", "Fallida"
        PENDIENTE = "PENDIENTE", "Pendiente de envío"
        EN_ENVIO = "EN_ENVIO", "En envío"
        ACEPTADA = "ACEPTADA", "Aceptada por el servicio de correo"

    respuesta = models.ForeignKey(RespuestaInstitucional, on_delete=models.PROTECT, related_name="comunicaciones")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    medio = models.CharField(max_length=16)
    resultado = models.CharField(max_length=12, choices=Resultado.choices)
    destinatario = models.CharField(max_length=254, blank=True)
    evidencia = models.TextField(blank=True)
    publicar = models.BooleanField(default=False)
    fecha = models.DateTimeField(auto_now_add=True)
    procesada_en = models.DateTimeField(null=True)


class AdjuntoPrivado(models.Model):
    requerimiento = models.ForeignKey(Requerimiento, on_delete=models.PROTECT, related_name="adjuntos")
    gestion = models.ForeignKey(GestionInterna, on_delete=models.PROTECT, null=True, blank=True)
    comunicacion = models.ForeignKey(ComunicacionResolucion, on_delete=models.PROTECT, null=True, blank=True)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    nombre = models.CharField(max_length=150)
    contenido = models.BinaryField(editable=False)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("pk",)
        constraints = [
            models.CheckConstraint(condition=models.Q(gestion__isnull=True) | models.Q(comunicacion__isnull=True),
                                   name="adjunto_un_solo_origen"),
        ]


class EncuestaSatisfaccion(models.Model):
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.PROTECT, null=True, blank=True)
    requerimiento = models.ForeignKey(
        Requerimiento,
        on_delete=models.CASCADE,
        related_name="encuestas",
        null=True,
        blank=True,
    )
    puntaje = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    calidad = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    claridad = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    trato = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.TextField(blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado_en"]

    def __str__(self):
        return f"Encuesta #{self.pk} - Puntaje {self.puntaje}/5"
