from .settings import *  # noqa: F403

OIRS_LIMITE_POST_POR_MINUTO = 1000
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    },
}
