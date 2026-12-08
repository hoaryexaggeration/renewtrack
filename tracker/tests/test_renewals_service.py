"""Tests for the due-item collection used by the API and the reminder command."""

from __future__ import annotations

from datetime import timedelta

import pytest

from tracker.models import ReminderLog
from tracker.services.renewals import (
    MAX_WINDOW_DAYS,
    collect_due_renewals,
    collect_items_for_window,
)
from tracker.tests.factories import TODAY, make_certificate, make_client, make_domain, make_plan

pytestmark = pytest.mark.django_db


def test_collect_due_items_returns_all_three_types_sorted_by_expiry() -> None:
    """Domains, plans and certificates inside the window come back oldest first."""
    client = make_client()
    domain = make_domain(client, name="seven.example", days_from_today=7)
    make_plan(client, plan_name="Starter", days_from_today=30)
    make_certificate(domain, days_from_today=0)
    make_domain(client, name="far.example", days_from_today=31)
    make_domain(client, name="expired.example", days_from_today=-1)

    items = collect_due_renewals(30, TODAY)

    assert [(item.item_type, item.name, item.days_left) for item in items] == [
        (ReminderLog.ItemType.SSL_CERTIFICATE, "seven.example", 0),
        (ReminderLog.ItemType.DOMAIN, "seven.example", 7),
        (ReminderLog.ItemType.HOSTING_PLAN, "Starter", 30),
    ]
    assert [item.expires_on for item in items][0] == TODAY


def test_collect_due_items_includes_client_details() -> None:
    """Each row carries the client id, name and email needed for an email."""
    client = make_client(name="Zawadi Studio", email="hello@zawadi.example")
    domain = make_domain(client, name="zawadi.example", days_from_today=3)

    (item,) = collect_due_renewals(30, TODAY)

    assert item.item_id == domain.pk
    assert item.client_id == client.pk
    assert item.client_name == "Zawadi Studio"
    assert item.client_email == "hello@zawadi.example"


def test_collect_due_items_measures_days_from_the_given_today() -> None:
    """days_left follows the caller's date, never the system clock."""
    client = make_client()
    make_domain(client, name="fixed.example", days_from_today=7)

    (item,) = collect_due_renewals(30, TODAY - timedelta(days=3))

    assert item.days_left == 10


def test_collect_due_items_rejects_a_negative_window() -> None:
    """A negative window is a programming error, not an empty result."""
    with pytest.raises(ValueError):
        collect_due_renewals(-1, TODAY)


def test_collect_due_items_rejects_a_window_that_would_overflow_dates() -> None:
    """A huge window is refused instead of raising OverflowError from timedelta."""
    with pytest.raises(ValueError):
        collect_due_renewals(MAX_WINDOW_DAYS + 1, TODAY)
    with pytest.raises(ValueError):
        collect_due_renewals(10**12, TODAY)


def test_collect_items_for_window_returns_only_the_exact_day() -> None:
    """A 7-day window means items expiring in exactly seven days."""
    client = make_client()
    make_domain(client, name="seven.example", days_from_today=7)
    make_domain(client, name="eight.example", days_from_today=8)
    make_plan(client, plan_name="Seven day plan", days_from_today=7)

    items = collect_items_for_window(7, TODAY)

    assert sorted(item.name for item in items) == ["Seven day plan", "seven.example"]
    assert all(item.days_left == 7 for item in items)


def test_collect_items_for_window_accepts_zero() -> None:
    """A zero-day window finds items expiring today."""
    client = make_client()
    domain = make_domain(client, name="today.example", days_from_today=1)
    make_certificate(domain, days_from_today=0)

    items = collect_items_for_window(0, TODAY)

    assert len(items) == 1
    assert items[0].item_type == ReminderLog.ItemType.SSL_CERTIFICATE


def test_collect_items_for_window_rejects_a_negative_window() -> None:
    """A negative window is rejected rather than silently returning nothing."""
    with pytest.raises(ValueError):
        collect_items_for_window(-7, TODAY)
