import json
import re
import secrets

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import EmailValidator
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from .seguridad import supera_limite


VIGENCIA = 600
BACKENDS_PRIVADOS = {"django.core.mail.backends.smtp.EmailBackend", "django.core.mail.backends.locmem.EmailBackend"}


def huella(valor):
    return salted_hmac("oirs.verificacion-correo.v1", valor, algorithm="sha256").hexdigest()


@sensitive_variables("contexto", "cuerpo", "destinatario")
def enviar_privado(asunto, plantilla, contexto, destinatario):
    if settings.EMAIL_BACKEND not in BACKENDS_PRIVADOS:
        return False
    try:
        cuerpo = render_to_string(plantilla, contexto)
        return send_mail(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, [destinatario]) == 1
    except Exception:
        return False


@never_cache
@require_POST
@sensitive_variables("codigo", "correo")
def solicitar_codigo(request):
    if supera_limite(request, "verificar_correo", 5, VIGENCIA):
        return JsonResponse({"error": "Espera unos minutos antes de pedir otro código."}, status=429)
    try:
        if request.content_type != "application/json" or len(request.body) > 2048:
            raise ValueError
        correo = json.loads(request.body)["correo"].strip()
        if len(correo) > 120:
            raise ValueError
        EmailValidator()(correo)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ValidationError):
        return JsonResponse({"error": "Ingresa un correo válido."}, status=400)
    if not cache.add("oirs:correo:cuota:" + huella(correo.casefold()), 1, 60):
        return JsonResponse({"error": "Espera un minuto antes de solicitar otro código para ese correo."}, status=429)
    reto = secrets.token_urlsafe(24)
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    if not enviar_privado("OIRS · Verifica tu correo", "correo/verificar.txt", {"codigo": codigo}, correo):
        return JsonResponse({"error": "No pudimos enviar el código. Puedes registrar la solicitud y guardar los datos en pantalla."}, status=503)
    cache.set("oirs:correo:reto:" + reto, huella(f"{reto}:{correo}:{codigo}"), VIGENCIA)
    cache.set("oirs:correo:intentos:" + reto, 0, VIGENCIA)
    return JsonResponse({"reto": reto}, status=201)


def verificar_codigo(reto, codigo, correo):
    if not correo or not isinstance(reto, str) or not isinstance(codigo, str):
        return False
    if not re.fullmatch(r"[A-Za-z0-9_-]{32}", reto) or not re.fullmatch(r"[0-9]{6}", codigo):
        return False
    esperado = cache.get("oirs:correo:reto:" + reto)
    try:
        intentos = cache.incr("oirs:correo:intentos:" + reto)
    except ValueError:
        return False
    return (bool(esperado) and intentos <= 5 and constant_time_compare(esperado, huella(f"{reto}:{correo}:{codigo}"))
            and cache.add("oirs:correo:usado:" + reto, 1, VIGENCIA))
