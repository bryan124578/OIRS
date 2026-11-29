import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ["SECRET_KEY"]

DEBUG = os.getenv("DEBUG", "False").strip().lower() == "true"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "gestion",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "gestion.seguridad.LimitarCargaMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "gestion.seguridad.ProtegerEscriturasMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ["DB_NAME"],
        "USER": os.environ["DB_USER"],
        "PASSWORD": os.environ["DB_PASSWORD"],
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "es-cl"

TIME_ZONE = "America/Santiago"

OIRS_LIMITE_POST_POR_MINUTO = 10
OIRS_HTTPS = os.getenv("OIRS_HTTPS", "False").strip().lower() == "true"
SECURE_SSL_REDIRECT = OIRS_HTTPS
SESSION_COOKIE_SECURE = OIRS_HTTPS
CSRF_COOKIE_SECURE = OIRS_HTTPS
SECURE_HSTS_SECONDS = int(os.getenv("OIRS_HSTS_SECONDS", "0")) if OIRS_HTTPS else 0
STATIC_ROOT = BASE_DIR / "staticfiles"

EMAIL_BACKEND = os.getenv("OIRS_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("OIRS_SMTP_HOST", "localhost")
EMAIL_PORT = int(os.getenv("OIRS_SMTP_PORT", "587"))
EMAIL_HOST_USER = os.getenv("OIRS_SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("OIRS_SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("OIRS_SMTP_TLS", "True").strip().lower() == "true"
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("OIRS_EMAIL_FROM", "oirs@example.invalid")
OIRS_AVISOS_INTERNOS_CORREO = os.getenv("OIRS_AVISOS_INTERNOS_CORREO", "False").strip().lower() == "true"

OIRS_PLAZO_DIAS_HABILES = int(os.getenv("OIRS_PLAZO_DIAS_HABILES", "15"))
OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES = int(os.getenv("OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES", "3"))
if OIRS_PLAZO_DIAS_HABILES < 1 or not 0 <= OIRS_UMBRAL_VENCIMIENTO_DIAS_HABILES <= OIRS_PLAZO_DIAS_HABILES:
    raise ValueError("El plazo OIRS debe ser positivo y el umbral debe estar entre cero y el plazo.")

USE_I18N = True

USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
