from collections import Counter
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from django.utils import timezone

from .models import Feriado, PoliticaPlazo, Requerimiento


SANTIAGO = ZoneInfo("America/Santiago")
UN_DIA = timedelta(days=1)


class SituacionPlazo(models.TextChoices):
    DENTRO = "DENTRO", "Dentro del plazo"
    PROXIMO = "PROXIMO", "Próximo a vencer"
    VENCIDO = "VENCIDO", "Vencido"
    RESUELTO_DENTRO = "RESUELTO_DENTRO", "Resuelto dentro del plazo"
    RESUELTO_FUERA = "RESUELTO_FUERA", "Resuelto fuera del plazo"
    INDETERMINADO = "INDETERMINADO", "Cumplimiento indeterminado"


class CalendarioPlazos:
    def __init__(self, feriados, hoy=None, politicas=()):
        self.feriados = frozenset(feriados)
        self.hoy = hoy if hoy is not None else timezone.localdate(timezone=SANTIAGO)
        self.dias_habiles = settings.OIRS_PLAZO_DIAS_HABILES
        self.umbral = settings.OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES
        self.limites = {}
        self.politicas = tuple(politicas)

    @classmethod
    def desde_base(cls):
        return cls(Feriado.objects.values_list("fecha", flat=True),
                   politicas=PoliticaPlazo.objects.values_list("vigente_desde", "dias_habiles", "umbral"))

    def parametros(self, instante):
        return next(((dias, umbral) for inicio, dias, umbral in self.politicas if inicio <= instante),
                    (self.dias_habiles, self.umbral))

    def es_habil(self, fecha):
        return fecha.weekday() < 5 and fecha not in self.feriados

    def limite(self, inicio, dias=None):
        dias = self.dias_habiles if dias is None else dias
        clave = (inicio, dias)
        if clave not in self.limites:
            fecha = inicio
            while dias:
                fecha += UN_DIA
                if self.es_habil(fecha):
                    dias -= 1
            self.limites[clave] = fecha
        return self.limites[clave]

    def situacion(self, creado_en, estado, resuelto_en):
        if creado_en is None:
            return None, SituacionPlazo.INDETERMINADO, None
        inicio = timezone.localdate(creado_en, SANTIAGO)
        dias, umbral = self.parametros(creado_en)
        limite = self.limite(inicio, dias)
        if inicio > self.hoy:
            return limite, SituacionPlazo.INDETERMINADO, None
        if estado == Requerimiento.Estado.RESUELTO:
            if resuelto_en is None:
                return limite, SituacionPlazo.INDETERMINADO, None
            resolucion = timezone.localdate(resuelto_en, SANTIAGO)
            if not inicio <= resolucion <= self.hoy:
                return limite, SituacionPlazo.INDETERMINADO, None
            situacion = SituacionPlazo.RESUELTO_DENTRO if resolucion <= limite else SituacionPlazo.RESUELTO_FUERA
            return limite, situacion, None
        if estado not in (Requerimiento.Estado.PENDIENTE, Requerimiento.Estado.EN_PROCESO) or resuelto_en is not None:
            return limite, SituacionPlazo.INDETERMINADO, None
        if self.hoy > limite:
            return limite, SituacionPlazo.VENCIDO, None
        restantes = sum(self.es_habil(self.hoy + timedelta(days=dia)) for dia in range(1, (limite - self.hoy).days + 1))
        situacion = SituacionPlazo.PROXIMO if restantes <= umbral else SituacionPlazo.DENTRO
        return limite, situacion, restantes

    def resumen(self, registro):
        evidencia = registro.resuelto_en if registro.etapa in (
            Requerimiento.Etapa.RESPONDIDO, Requerimiento.Etapa.CERRADO,
        ) else None
        limite, situacion, restantes = self.situacion(registro.creado_en, registro.estado, evidencia)
        return {
            "fecha_limite": limite.isoformat() if limite else None,
            "codigo": situacion.value,
            "etiqueta": situacion.label,
            "dias_habiles_restantes": restantes,
        }

    def indicadores(self, filas):
        conteos = Counter(self.situacion(*fila)[1] for fila in filas)
        dentro = conteos[SituacionPlazo.RESUELTO_DENTRO]
        evaluados = dentro + conteos[SituacionPlazo.RESUELTO_FUERA]
        dias, umbral = self.parametros(timezone.now())
        return {
            "dias_habiles": dias,
            "umbral_dias_habiles": umbral,
            "por_situacion": [
                {"codigo": situacion.value, "etiqueta": situacion.label, "total": conteos[situacion]}
                for situacion in SituacionPlazo
            ],
            "porcentaje_cumplimiento": round(100 * dentro / evaluados, 2) if evaluados else None,
        }
