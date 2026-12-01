"""Minimal Django settings for Washington Apple Health Retell guide."""

from pathlib import Path

from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config("SECRET_KEY", default="wt-ai-guide-dev-secret-change-me")
DEBUG = config("DEBUG", default=True, cast=bool)
ALLOWED_HOSTS = [
    h.strip()
    for h in config("ALLOWED_HOSTS", default="*").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "common",
    "form_filler",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

# No DB models are required for outbound Retell calls.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    "UNAUTHENTICATED_USER": None,
}

CORS_ALLOW_ALL_ORIGINS = config("CORS_ALLOW_ALL_ORIGINS", default=True, cast=bool)

# Retell / Apple Health
BACKEND_URL = config("BACKEND_URL", default="").rstrip("/")
DEFAULT_COUNTRY_CODE = config("DEFAULT_COUNTRY_CODE", default="+1")
RETELL_API_KEY = config("RETELL_API_KEY", default="")
RETELL_FROM_NUMBER = config("RETELL_FROM_NUMBER", default="")
RETELL_MODEL = config("RETELL_MODEL", default="")
RETELL_VOICE = config("RETELL_VOICE", default="")
RETELL_SSL_VERIFY = config("RETELL_SSL_VERIFY", default=True, cast=bool)
FORM_FILLER_FROM_NUMBER = config("FORM_FILLER_FROM_NUMBER", default="")
FORM_FILLER_APPLE_HEALTH_AGENT_ID = config(
    "FORM_FILLER_APPLE_HEALTH_AGENT_ID", default=""
)
FORM_FILLER_ORG_NAME = config("FORM_FILLER_ORG_NAME", default="Medicaid Assist")
FORM_FILLER_WEBHOOK_URL = config("FORM_FILLER_WEBHOOK_URL", default="")

# Twilio SMS (Washington Connection link)
TWILIO_ACCOUNT_SID = config("TWILIO_ACCOUNT_SID", default="")
TWILIO_AUTH_TOKEN = config("TWILIO_AUTH_TOKEN", default="")
TWILIO_PHONE_NUMBER = config("TWILIO_PHONE_NUMBER", default="")
WASHINGTON_CONNECTION_LINK = config(
    "WASHINGTON_CONNECTION_LINK",
    default="https://www.washingtonconnection.org/home/",
).strip()
FORM_FILLER_HOW_TO_VIDEO_LINK = config(
    "FORM_FILLER_HOW_TO_VIDEO_LINK", default=""
).strip()
LIVE_AGENT_NAME = config("LIVE_AGENT_NAME", default="Live Agent").strip()
LIVE_AGENT_TITLE = config(
    "LIVE_AGENT_TITLE", default="Live Enrollment Specialist"
).strip()
LIVE_AGENT_PHONE = config("LIVE_AGENT_PHONE", default="").strip()
LIVE_AGENT_HOURS = config(
    "LIVE_AGENT_HOURS", default="Mon–Fri 9:00 AM – 5:00 PM PT"
).strip()
