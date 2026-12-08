"""Tests for the two management commands.

The commands take no ``today`` argument, so these tests build fixtures relative
to the current local date instead of hard-coding one.
"""

from __future__ import annotations

from datetime import timedelta
from io import StringIO

import pytest
import requests
import responses
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from tracker.models import (
    Client,
    Domain,
    HostingPlan,
    ReminderLog,
    SSLCertificate,
    UptimeCheck,
)
from tracker.tests.factories import make_client

pytestmark = pytest.mark.django_db


def make_domain_expiring_in(days: int, name: str = "command.example") -> Domain:
    """Create a domain expiring ``days`` days from the real local date."""
    client = make_client()
    return Domain.objects.create(
        client=client,
        name=name,
        registrar="Example Registrar",
        expires_on=timezone.localdate() + timedelta(days=days),
    )


def test_send_renewal_reminders_emails_and_logs(mailoutbox) -> None:
    """The command emails the client and records what it sent."""
    make_domain_expiring_in(30)
    out = StringIO()

    call_command("send_renewal_reminders", "--days", "30", stdout=out)

    assert len(mailoutbox) == 1
    assert ReminderLog.objects.count() == 1
    assert "emails sent: 1" in out.getvalue()
    assert "items skipped (already reminded): 0" in out.getvalue()


def test_send_renewal_reminders_accepts_several_windows(mailoutbox) -> None:
    """Two --days flags produce two separate reminder windows."""
    make_domain_expiring_in(30, name="thirty.example")
    make_domain_expiring_in(7, name="seven.example")
    out = StringIO()

    call_command("send_renewal_reminders", "--days", "30", "--days", "7", stdout=out)

    assert ReminderLog.objects.count() == 2
    assert sorted(ReminderLog.objects.values_list("days_before", flat=True)) == [7, 30]
    assert len(mailoutbox) == 2


def test_send_renewal_reminders_dry_run_changes_nothing(mailoutbox) -> None:
    """--dry-run lists the recipients, sends nothing and records nothing."""
    make_domain_expiring_in(30)
    out = StringIO()

    call_command("send_renewal_reminders", "--days", "30", "--dry-run", stdout=out)

    assert len(mailoutbox) == 0
    assert ReminderLog.objects.count() == 0
    assert "Dry run - emails sent: 0" in out.getvalue()
    assert "items reminded: 1" in out.getvalue()
    assert "would email:" in out.getvalue()
    assert "acme@example.com" in out.getvalue()


def test_send_renewal_reminders_dry_run_with_nothing_due(mailoutbox) -> None:
    """With nothing due, the dry run says so instead of printing an empty list."""
    out = StringIO()

    call_command("send_renewal_reminders", "--days", "7", "--dry-run", stdout=out)

    assert "would email: nobody" in out.getvalue()
    assert len(mailoutbox) == 0


def test_send_renewal_reminders_rejects_invalid_windows() -> None:
    """Negative and zero windows are usage errors, reported as a CommandError."""
    for bad_window in ("-5", "0"):
        with pytest.raises(CommandError):
            call_command("send_renewal_reminders", "--days", bad_window, stdout=StringIO())


@responses.activate
def test_check_uptime_stores_a_check_per_domain() -> None:
    """Every tracked domain is probed and stored."""
    responses.add(responses.GET, "https://one.example", status=200)
    responses.add(responses.GET, "https://two.example", status=200)
    make_domain_expiring_in(30, name="one.example")
    make_domain_expiring_in(30, name="two.example")
    out = StringIO()

    call_command("check_uptime", stdout=out)

    assert UptimeCheck.objects.count() == 2
    assert UptimeCheck.objects.filter(is_up=True).count() == 2
    assert "Checked 2 domain(s): 2 up, 0 down." in out.getvalue()


@responses.activate
def test_check_uptime_records_failures_and_continues() -> None:
    """One unreachable domain does not stop the others being checked."""
    responses.add(responses.GET, "https://healthy.example", status=200)
    responses.add(
        responses.GET,
        "https://broken.example",
        body=requests.exceptions.ConnectionError("connection refused"),
    )
    make_domain_expiring_in(30, name="healthy.example")
    make_domain_expiring_in(30, name="broken.example")
    out = StringIO()

    call_command("check_uptime", stdout=out)

    assert UptimeCheck.objects.filter(is_up=True).count() == 1
    down = UptimeCheck.objects.get(is_up=False)
    assert down.domain.name == "broken.example"
    assert down.error == "Connection failed"
    assert "1 up, 1 down" in out.getvalue()


@responses.activate
def test_check_uptime_can_target_one_domain() -> None:
    """--domain limits the run to the named domain."""
    responses.add(responses.GET, "https://picked.example", status=200)
    make_domain_expiring_in(30, name="picked.example")
    make_domain_expiring_in(30, name="ignored.example")

    call_command("check_uptime", "--domain", "picked.example", stdout=StringIO())

    (check,) = UptimeCheck.objects.all()
    assert check.domain.name == "picked.example"


def test_check_uptime_rejects_an_unknown_domain() -> None:
    """Naming a domain that is not tracked is a usage error."""
    with pytest.raises(CommandError):
        call_command("check_uptime", "--domain", "missing.example", stdout=StringIO())


def test_check_uptime_rejects_a_non_positive_timeout() -> None:
    """A zero timeout can never succeed, so it is refused up front."""
    with pytest.raises(CommandError):
        call_command("check_uptime", "--timeout", "0", stdout=StringIO())


def test_check_uptime_rejects_a_non_finite_timeout() -> None:
    """``nan`` and ``inf`` are floats but not timeouts, and must not crash requests."""
    for bad_timeout in ("nan", "inf"):
        with pytest.raises(CommandError):
            call_command("check_uptime", "--timeout", bad_timeout, stdout=StringIO())


def test_check_uptime_reports_no_domains_cleanly() -> None:
    """With nothing tracked the command still finishes and says so."""
    out = StringIO()

    call_command("check_uptime", stdout=out)

    assert "Checked 0 domain(s): 0 up, 0 down." in out.getvalue()


def test_seed_demo_data_creates_related_rows() -> None:
    """The seed command fills every model with data that hangs together."""
    out = StringIO()

    call_command("seed_demo_data", stdout=out)

    assert Client.objects.count() == 4
    assert Domain.objects.count() == 5
    assert HostingPlan.objects.count() == 3
    assert SSLCertificate.objects.count() == 3
    assert UptimeCheck.objects.count() == 15
    assert "clients: 4 created" in out.getvalue()

    acme = Domain.objects.get(name="acmetraders.co.ke")
    assert acme.client.name == "Acme Traders Ltd"
    assert acme.days_until_expiry() == 12
    assert UptimeCheck.objects.filter(domain=acme, is_up=False).count() == 1


RDAP_URL = "https://rdap.org/domain/example.com"


@responses.activate
def test_domain_status_prints_a_registered_name() -> None:
    """The command prints the name, the word REGISTERED and the registry status."""
    responses.add(responses.GET, RDAP_URL, status=200, json={"status": ["active"]})
    out = StringIO()

    call_command("domain_status", "example.com", stdout=out)

    assert "example.com: REGISTERED (active)" in out.getvalue()


@responses.activate
def test_domain_status_prints_an_available_name() -> None:
    """A 404 from the registry prints AVAILABLE."""
    responses.add(responses.GET, RDAP_URL, status=404)
    out = StringIO()

    call_command("domain_status", "example.com", stdout=out)

    assert "example.com: AVAILABLE" in out.getvalue()


@responses.activate
def test_domain_status_fails_when_the_registry_cannot_answer() -> None:
    """An unusable answer is an error, never a claim that the name is free."""
    responses.add(responses.GET, RDAP_URL, status=500)

    with pytest.raises(CommandError):
        call_command("domain_status", "example.com", stdout=StringIO())


def test_domain_status_rejects_invalid_input() -> None:
    """Impossible input is a usage error."""
    with pytest.raises(CommandError):
        call_command("domain_status", "not a domain", stdout=StringIO())


def test_seed_demo_data_is_safe_to_run_twice() -> None:
    """A second run creates nothing and leaves the uptime history alone."""
    call_command("seed_demo_data", stdout=StringIO())
    second_run = StringIO()

    call_command("seed_demo_data", stdout=second_run)

    assert Client.objects.count() == 4
    assert Domain.objects.count() == 5
    assert HostingPlan.objects.count() == 3
    assert SSLCertificate.objects.count() == 3
    assert UptimeCheck.objects.count() == 15
    assert "clients: 0 created" in second_run.getvalue()
    assert "uptime checks: 0 created" in second_run.getvalue()
