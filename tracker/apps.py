"""App configuration for the tracker app."""

from __future__ import annotations

from django.apps import AppConfig


class TrackerConfig(AppConfig):
    """Register the tracker app with Django."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "tracker"
