"""Root URL configuration for RenewTrack."""

from __future__ import annotations

from django.contrib import admin
from django.urls import include, path

# Static files are served by ``runserver`` in development and by WhiteNoise (see
# MIDDLEWARE in settings.py) everywhere else, so this module stays API-only.
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("tracker.urls")),
]
