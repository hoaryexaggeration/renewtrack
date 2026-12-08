"""Tests for the reminder service: one email per client, once per window."""

from __future__ import annotations

import pytest

from tracker.models import ReminderLog
from tracker.services.reminders import build_reminder_body, send_renewal_reminders
from tracker.services.renewals import collect_items_for_window
from tracker.tests.factories import TODAY, make_client, make_domain, make_plan

pytestmark = pytest.mark.django_db


def test_sends_one_email_per_client_listing_all_due_items(mailoutbox) -> None:
    """A client with two due items gets a single combined email."""
    client = make_client(name="Acme Ltd", email="ops@acme.example")
    make_domain(client, name="acme.example", days_from_today=7)
    make_plan(client, plan_name="Business Hosting", days_from_today=30)

    result = send_renewal_reminders(windows=[30, 7], today=TODAY)

    assert result.emails_sent == 1
    assert result.items_reminded == 2
    assert result.items_skipped == 0
    assert len(mailoutbox) == 1
    message = mailoutbox[0]
    assert message.to == ["ops@acme.example"]
    assert "acme.example" in message.body
    assert "Business Hosting" in message.body
    assert "2026-03-08" in message.body


def test_records_one_reminder_log_row_per_item_and_window(mailoutbox) -> None:
    """The log stores the exact window that was reminded."""
    client = make_client()
    domain = make_domain(client, name="logged.example", days_from_today=7)

    send_renewal_reminders(windows=[7], today=TODAY)

    (log_entry,) = ReminderLog.objects.all()
    assert log_entry.item_type == ReminderLog.ItemType.DOMAIN
    assert log_entry.item_id == domain.pk
    assert log_entry.days_before == 7
    assert log_entry.client_id == client.pk


def test_second_run_skips_items_already_reminded(mailoutbox) -> None:
    """Running the same window twice sends nothing the second time."""
    client = make_client()
    make_domain(client, name="once.example", days_from_today=7)

    first = send_renewal_reminders(windows=[7], today=TODAY)
    second = send_renewal_reminders(windows=[7], today=TODAY)

    assert first.emails_sent == 1
    assert second.emails_sent == 0
    assert second.items_skipped == 1
    assert len(mailoutbox) == 1


def test_dry_run_sends_nothing_and_records_nothing(mailoutbox) -> None:
    """A dry run reports the work but leaves no trace."""
    client = make_client()
    make_domain(client, name="dry.example", days_from_today=30)

    result = send_renewal_reminders(windows=[30], today=TODAY, dry_run=True)

    assert result.dry_run is True
    assert result.emails_sent == 0
    assert result.items_reminded == 1
    assert len(mailoutbox) == 0
    assert ReminderLog.objects.count() == 0


def test_each_client_gets_their_own_email(mailoutbox) -> None:
    """Two clients with due items receive two separate messages."""
    first_client = make_client(name="First", email="first@example.com")
    second_client = make_client(name="Second", email="second@example.com")
    make_domain(first_client, name="first.example", days_from_today=7)
    make_domain(second_client, name="second.example", days_from_today=7)

    result = send_renewal_reminders(windows=[7], today=TODAY)

    assert result.emails_sent == 2
    recipients = sorted(message.to[0] for message in mailoutbox)
    assert recipients == ["first@example.com", "second@example.com"]


def test_items_outside_the_window_are_not_emailed(mailoutbox) -> None:
    """An item expiring in 10 days is untouched by the 7-day window."""
    client = make_client()
    make_domain(client, name="ten.example", days_from_today=10)

    result = send_renewal_reminders(windows=[7], today=TODAY)

    assert result.emails_sent == 0
    assert result.items_reminded == 0
    assert len(mailoutbox) == 0


def test_build_reminder_body_names_the_item_and_window() -> None:
    """The body is plain text a client can read without HTML."""
    client = make_client(name="Acme Ltd")
    make_domain(client, name="acme.example", days_from_today=7)
    items = collect_items_for_window(7, TODAY)

    body = build_reminder_body("Acme Ltd", [(7, items[0])])

    assert body.startswith("Hello Acme Ltd,")
    assert "- acme.example (domain) expires on 2026-03-08, in 7 days" in body


def test_build_reminder_body_uses_a_singular_day() -> None:
    """A one-day window reads "in 1 day", not "in 1 days"."""
    client = make_client(name="Acme Ltd")
    make_domain(client, name="acme.example", days_from_today=1)
    items = collect_items_for_window(1, TODAY)

    body = build_reminder_body("Acme Ltd", [(1, items[0])])

    assert "in 1 day" in body
    assert "in 1 days" not in body


def test_rejects_an_empty_window_list() -> None:
    """Sending with no windows would be a silent no-op, so it is an error."""
    with pytest.raises(ValueError):
        send_renewal_reminders(windows=[], today=TODAY)


def test_rejects_a_non_positive_window() -> None:
    """Negative and zero windows cannot mean anything."""
    for bad_window in (-1, 0):
        with pytest.raises(ValueError):
            send_renewal_reminders(windows=[bad_window], today=TODAY)


def test_client_with_no_due_items_gets_no_email(mailoutbox) -> None:
    """A client whose items are outside the window is not emailed at all."""
    make_client(name="Quiet Client", email="quiet@example.com")

    result = send_renewal_reminders(windows=[30, 7], today=TODAY)

    assert result.emails_sent == 0
    assert result.recipients == []
    assert len(mailoutbox) == 0
