import sys
from getpass import getpass

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import authenticate
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from gestion.consultas import identificar_folio
from gestion.models import Requerimiento
from gestion.seguimiento import emitir_codigo


class Command(BaseCommand):
    help = "Reemite el código privado tras verificar la identidad por un canal autorizado."

    def add_arguments(self, parser):
        parser.add_argument("folio")

    def handle(self, *args, **options):
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise CommandError("La reemisión requiere una terminal interactiva privada.")
        folio = options["folio"].strip().upper()
        identificador = identificar_folio(folio)
        if identificador is None:
            raise CommandError("Folio inválido.")
        usuario = authenticate(username=input("Cuenta técnica: ").strip(), password=getpass())
        if not usuario or not usuario.is_superuser:
            raise CommandError("Operación reservada al superusuario activo.")
        confirmacion = input("Si verificaste la identidad por un canal autorizado, escribe VERIFICADO: ")
        if confirmacion != "VERIFICADO":
            raise CommandError("Operación cancelada.")
        codigo, huella = emitir_codigo()
        with transaction.atomic():
            if not Requerimiento.objects.filter(pk=identificador).update(seguimiento_hash=huella):
                raise CommandError("Requerimiento inexistente.")
            LogEntry.objects.create(
                user=usuario,
                content_type=ContentType.objects.get_for_model(Requerimiento),
                object_id=str(identificador),
                object_repr=folio,
                action_flag=CHANGE,
                change_message="Reemisión de código privado por verificación presencial o canal autorizado.",
            )
        self.stdout.write(f"Entrega este código por el canal verificado y evita registrarlo: {codigo}")
