"""Django settings for RenewTrack.

Deployment-specific values come from environment variables; see ``.env.example``.
Local development and the tests use SQLite.  Setting ``POSTGRES_HOST`` switches to
PostgreSQL, which is what ``docker compose`` does.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from django.core.exceptions import ImproperlyConfigured

BASE_DIR: Final[Path] = Path(__file__).resolve().parent.parent

# Used only when nobody configured a secret.  Deliberately recognisable so a
# production start-up with no real secret fails loudly below.
DEV_SECRET_KEY: Final[str] = "dev-only-insecure-secret-key"


def env_str(name: str, default: str) -> str:
    """Return the environment variable ``name`` as text, or ``default`` if unset."""
    return os.environ.get(name, default)


def env_bool(name: str, default: bool) -> bool:
    """Return the environment variable ``name`` as a boolean.

    Accepts ``1``, ``true``, ``yes`` and ``on`` (any case) as True.
    """
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    """Return a comma-separated environment variable as a list of clean strings."""
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def build_databases() -> dict[str, dict[str, object]]:
    """Return the ``DATABASES`` setting.

    SQLite (``db.sqlite3`` next to ``manage.py``) is the default so a fresh clone
    runs with no services.  As soon as ``POSTGRES_HOST`` is set, the ``POSTGRES_*``
    variables are used to connect to PostgreSQL instead.
    """
    postgres_host = os.environ.get("POSTGRES_HOST", "").strip()

    if not postgres_host:
        return {
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": BASE_DIR / "db.sqlite3",
            }
        }

    return {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env_str("POSTGRES_DB", "renewtrack"),
            "USER": env_str("POSTGRES_USER", "renewtrack"),
            "PASSWORD": env_str("POSTGRES_PASSWORD", ""),
            "HOST": postgres_host,
            "PORT": env_str("POSTGRES_PORT", "5432"),
        }
    }


SECRET_KEY: str = env_str("DJANGO_SECRET_KEY", DEV_SECRET_KEY)
DEBUG: bool = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS: list[str] = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

if not DEBUG and SECRET_KEY == DEV_SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY must be set to a real secret when DJANGO_DEBUG is false."
    )

INSTALLED_APPS: Final[list[str]] = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "tracker",
]

MIDDLEWARE: Final[list[str]] = [
    "django.middleware.security.SecurityMiddleware",
    # Serves collected static files straight from gunicorn; it must sit directly
    # below SecurityMiddleware so it can answer before the rest of the stack.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF: Final[str] = "config.urls"

TEMPLATES: Final[list[dict[str, object]]] = [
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

WSGI_APPLICATION: Final[str] = "config.wsgi.application"
ASGI_APPLICATION: Final[str] = "config.asgi.application"

DATABASES: dict[str, dict[str, object]] = build_databases()

AUTH_PASSWORD_VALIDATORS: Final[list[dict[str, str]]] = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE: Final[str] = "en-us"
TIME_ZONE: Final[str] = "UTC"
USE_I18N: Final[bool] = True
USE_TZ: Final[bool] = True

STATIC_URL: Final[str] = "static/"
# ``collectstatic`` writes here and WhiteNoise serves from it.  Without it Django
# has nowhere to gather the admin's CSS and JavaScript for gunicorn to find.
STATIC_ROOT: Final[Path] = BASE_DIR / "staticfiles"

# Hashed, compressed filenames are only safe once ``collectstatic`` has run, which
# is true in the container (see entrypoint.sh).  In debug mode the plain storage
# keeps ``python manage.py runserver`` working without that extra step.
STORAGES: Final[dict[str, dict[str, str]]] = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

DEFAULT_AUTO_FIELD: Final[str] = "django.db.models.BigAutoField"

REST_FRAMEWORK: Final[dict[str, object]] = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

# Console backend: during local development reminder emails are printed to the
# terminal instead of being sent.  The test suite overrides this with the
# in-memory backend so it can inspect the messages.
EMAIL_BACKEND: str = env_str(
    "DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL: str = env_str("DEFAULT_FROM_EMAIL", "renewals@renewtrack.local")
