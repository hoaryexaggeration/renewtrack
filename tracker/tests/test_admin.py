"""Tests that the admin is actually usable for adding data by hand."""

from __future__ import annotations

from django.apps import apps
from django.contrib import admin


def test_every_tracker_model_is_registered_in_the_admin() -> None:
    """A model missing from the admin cannot be inspected after a command runs."""
    models = list(apps.get_app_config("tracker").get_models())

    assert models, "the tracker app should define models"
    assert [model.__name__ for model in models if not admin.site.is_registered(model)] == []


def test_admin_list_views_define_columns_and_search() -> None:
    """Each registered model gets list_display, search_fields and list_filter."""
    for model in apps.get_app_config("tracker").get_models():
        model_admin = admin.site._registry[model]
        assert model_admin.list_display, f"{model.__name__} needs list_display"
        assert model_admin.search_fields, f"{model.__name__} needs search_fields"
        assert model_admin.list_filter, f"{model.__name__} needs list_filter"
