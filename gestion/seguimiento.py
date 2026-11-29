import hashlib
import re
import secrets


def emitir_codigo():
    codigo = secrets.token_urlsafe(32)
    return codigo, huella_codigo(codigo)


def huella_codigo(codigo):
    if not isinstance(codigo, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", codigo):
        return None
    return hashlib.sha256(codigo.encode("ascii")).hexdigest()
