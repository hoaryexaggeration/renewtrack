"""Parsing of the optional query parameters the list endpoints accept.

Reading filters is an HTTP concern, so it lives outside both the views (which
stay thin) and the services (which stay framework-neutral).
"""

from __future__ import annotations

from datetime import date

from rest_framework.exceptions import ValidationError
from rest_framework.request import Request

from tracker.services.renewals import MAX_WINDOW_DAYS


def parse_client_id(request: Request) -> int | None:
    """Return the ``?client=`` filter as an integer, or None when it is absent."""
    raw = request.query_params.get("client")
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ValidationError({"client": "Must be an integer client id."}) from exc


def parse_expires_before(request: Request) -> date | None:
    """Return the ``?expires_before=`` filter as a date, or None when absent."""
    raw = request.query_params.get("expires_before")
    if raw in (None, ""):
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError({"expires_before": "Use an ISO date such as 2026-01-31."}) from exc


def parse_days(request: Request, default: int = 30) -> int:
    """Return the ``?days=`` window as an integer between 0 and 3650."""
    raw = request.query_params.get("days")
    if raw in (None, ""):
        return default
    try:
        days = int(raw)
    except ValueError as exc:
        raise ValidationError({"days": "Must be a whole number."}) from exc
    if not 0 <= days <= MAX_WINDOW_DAYS:
        raise ValidationError({"days": f"Must be between 0 and {MAX_WINDOW_DAYS}."})
    return days
