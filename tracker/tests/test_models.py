"""Tests for the expiry helpers and model defaults."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from tracker.models import HostingPlan, ReminderLog
from tracker.tests.factories import TODAY, make_certificate, make_client, make_domain, make_plan

pytestmark = pytest.mark.django_db


def test_days_until_expiry_counts_days_from_the_given_date() -> None:
    """A domain expiring a week after TODAY has seven days left."""
    domain = make_domain(make_client(), days_from_today=7)

    assert domain.days_until_expiry(TODAY) == 7
    assert domain.days_until_expiry(TODAY - timedelta(days=2)) == 9


def test_days_until_expiry_is_negative_once_expired() -> None:
    """Yesterday's expiry is -1 day away."""
    domain = make_domain(make_client(), days_from_today=-1)

    assert domain.days_until_expiry(TODAY) == -1


def test_days_until_expiry_defaults_to_the_current_local_date() -> None:
    """Called with no argument, the helper measures from today's real date."""
    domain = make_domain(make_client(), days_from_today=5)

    assert domain.days_until_expiry() == (domain.expires_on - timezone.localdate()).days


def test_is_expired_is_false_on_the_expiry_day_itself() -> None:
    """An item expiring today has not expired yet."""
    domain = make_domain(make_client(), days_from_today=0)

    assert domain.is_expired(TODAY) is False


def test_is_expired_is_true_the_day_after_expiry() -> None:
    """An item expiring yesterday is expired."""
    domain = make_domain(make_client(), days_from_today=-1)

    assert domain.is_expired(TODAY) is True


def test_is_due_within_includes_today_and_the_boundary() -> None:
    """Both today's expiry and the last day of the window count as due."""
    today_item = make_domain(make_client(), name="today.example", days_from_today=0)
    edge_item = make_domain(make_client(), name="edge.example", days_from_today=30)

    assert today_item.is_due_within(30, TODAY) is True
    assert edge_item.is_due_within(30, TODAY) is True


def test_is_due_within_excludes_the_day_after_the_window() -> None:
    """One day beyond the window is not due."""
    domain = make_domain(make_client(), days_from_today=31)

    assert domain.is_due_within(30, TODAY) is False


def test_is_due_within_excludes_expired_items() -> None:
    """Expired items are not 'due'; they are reported by is_expired instead."""
    domain = make_domain(make_client(), days_from_today=-3)

    assert domain.is_due_within(30, TODAY) is False


def test_plans_and_certificates_share_the_renewable_helpers() -> None:
    """The abstract base gives every renewable model the same arithmetic."""
    client = make_client()
    plan = make_plan(client, days_from_today=14)
    certificate = make_certificate(make_domain(client), days_from_today=14)

    assert plan.days_until_expiry(TODAY) == 14
    assert certificate.is_due_within(14, TODAY) is True


def test_hosting_plan_defaults_to_kes_and_active() -> None:
    """Money defaults to Kenyan shillings and new plans start active."""
    plan = make_plan(make_client())

    assert plan.currency == "KES"
    assert plan.status == HostingPlan.Status.ACTIVE


def test_reminder_log_is_unique_per_item_and_window() -> None:
    """The database refuses a second reminder for the same item and window."""
    client = make_client()
    ReminderLog.objects.create(
        client=client,
        item_type=ReminderLog.ItemType.DOMAIN,
        item_id=1,
        days_before=7,
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        ReminderLog.objects.create(
            client=client,
            item_type=ReminderLog.ItemType.DOMAIN,
            item_id=1,
            days_before=7,
        )


def test_string_representations_are_human_readable() -> None:
    """Admin and shell output show names, not object ids."""
    client = make_client(name="Zawadi Studio")
    domain = make_domain(client, name="zawadi.example")
    certificate = make_certificate(domain)

    assert str(client) == "Zawadi Studio"
    assert str(domain) == "zawadi.example"
    assert str(certificate) == "Certificate for zawadi.example"
    assert str(ReminderLog(item_type="domain", item_id=3, days_before=7)) == "domain #3 at 7 days"
