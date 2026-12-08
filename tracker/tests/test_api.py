"""Tests for the authenticated JSON API."""

from __future__ import annotations

import pytest
import responses
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from tracker.models import Client, Domain, ReminderLog, UptimeCheck
from tracker.tests.factories import make_certificate, make_client, make_domain, make_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    """A user that can authenticate against the API."""
    return get_user_model().objects.create_user(username="admin", password="correct-horse")


@pytest.fixture
def api_client(user) -> APIClient:
    """An API client already logged in as ``user``."""
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def test_list_endpoints_require_authentication() -> None:
    """Anonymous callers get 401, not data."""
    response = APIClient().get("/api/clients/")

    assert response.status_code == 401


def test_token_endpoint_returns_a_token_for_valid_credentials(user) -> None:
    """POST /api/token/ exchanges a username and password for a token."""
    response = APIClient().post(
        "/api/token/",
        {"username": "admin", "password": "correct-horse"},
        format="json",
    )

    assert response.status_code == 200
    assert list(response.json().keys()) == ["token"]


def test_token_endpoint_rejects_a_bad_password(user) -> None:
    """Wrong credentials are refused."""
    response = APIClient().post(
        "/api/token/",
        {"username": "admin", "password": "wrong"},
        format="json",
    )

    assert response.status_code == 400


def test_create_and_retrieve_a_client(api_client) -> None:
    """Clients can be created and read back."""
    created = api_client.post(
        "/api/clients/",
        {"name": "Acme Ltd", "email": "ops@acme.example", "phone": "+254700000000"},
        format="json",
    )

    assert created.status_code == 201
    detail = api_client.get(f"/api/clients/{created.json()['id']}/")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Acme Ltd"
    assert detail.json()["phone"] == "+254700000000"


def test_update_and_delete_a_client(api_client) -> None:
    """PATCH changes a field and DELETE removes the row."""
    client = make_client()

    patched = api_client.patch(
        f"/api/clients/{client.pk}/", {"phone": "+254711111111"}, format="json"
    )
    assert patched.status_code == 200
    assert patched.json()["phone"] == "+254711111111"

    deleted = api_client.delete(f"/api/clients/{client.pk}/")
    assert deleted.status_code == 204
    assert not Client.objects.filter(pk=client.pk).exists()


def test_domain_list_filters_by_client(api_client) -> None:
    """?client=<id> narrows the list to one client's domains."""
    first = make_client(name="First")
    second = make_client(name="Second", email="second@example.com")
    make_domain(first, name="first.example")
    make_domain(second, name="second.example")

    response = api_client.get("/api/domains/", {"client": first.pk})

    assert response.status_code == 200
    assert [row["name"] for row in response.json()["results"]] == ["first.example"]


def test_domain_list_filters_by_expires_before(api_client) -> None:
    """?expires_before= keeps only domains expiring strictly earlier."""
    client = make_client()
    make_domain(client, name="soon.example", days_from_today=5)
    make_domain(client, name="later.example", days_from_today=40)

    response = api_client.get("/api/domains/", {"expires_before": "2026-03-10"})

    assert [row["name"] for row in response.json()["results"]] == ["soon.example"]


def test_domain_list_rejects_bad_filter_values(api_client) -> None:
    """Malformed filters are a 400 with the offending field named."""
    bad_date = api_client.get("/api/domains/", {"expires_before": "not-a-date"})
    bad_client = api_client.get("/api/domains/", {"client": "abc"})

    assert bad_date.status_code == 400
    assert "expires_before" in bad_date.json()
    assert bad_client.status_code == 400
    assert "client" in bad_client.json()


def test_domains_can_be_created_and_updated(api_client) -> None:
    """Creating a domain stores client, registrar, flag and expiry."""
    client = make_client()

    created = api_client.post(
        "/api/domains/",
        {
            "client": client.pk,
            "name": "new.example",
            "registrar": "Example Registrar",
            "auto_renew": True,
            "expires_on": "2026-06-30",
        },
        format="json",
    )

    assert created.status_code == 201
    assert created.json()["expires_on"] == "2026-06-30"
    assert Domain.objects.get(name="new.example").auto_renew is True


def test_duplicate_domain_name_is_rejected(api_client) -> None:
    """A second domain with the same name gives a readable 400, not a crash."""
    client = make_client()
    make_domain(client, name="taken.example")

    response = api_client.post(
        "/api/domains/",
        {
            "client": client.pk,
            "name": "taken.example",
            "registrar": "Example Registrar",
            "expires_on": "2026-06-30",
        },
        format="json",
    )

    assert response.status_code == 400
    assert "name" in response.json()
    assert Domain.objects.filter(name="taken.example").count() == 1


def test_hosting_plan_list_filters_by_client_and_expiry(api_client) -> None:
    """Both filters work together on hosting plans."""
    first = make_client(name="First")
    second = make_client(name="Second", email="second@example.com")
    make_plan(first, plan_name="Keep me", days_from_today=10)
    make_plan(first, plan_name="Too far", days_from_today=90)
    make_plan(second, plan_name="Other client", days_from_today=10)

    response = api_client.get(
        "/api/hosting-plans/", {"client": first.pk, "expires_before": "2026-04-01"}
    )

    assert [row["plan_name"] for row in response.json()["results"]] == ["Keep me"]


def test_ssl_certificates_are_listed_and_created(api_client) -> None:
    """Certificates are exposed with their domain and issuer."""
    domain = make_domain(make_client(), name="cert.example")
    make_certificate(domain, issuer="Let's Encrypt")

    listed = api_client.get("/api/ssl-certificates/")
    created = api_client.post(
        "/api/ssl-certificates/",
        {"domain": domain.pk, "issuer": "DigiCert", "expires_on": "2026-09-01"},
        format="json",
    )

    assert listed.status_code == 200
    assert [row["issuer"] for row in listed.json()["results"]] == ["Let's Encrypt"]
    assert created.status_code == 201


def test_renewals_due_defaults_to_thirty_days(api_client) -> None:
    """The endpoint returns items inside 30 days, sorted, with days left.

    The endpoint has no ``today`` parameter, so the fixtures are built around
    the current local date rather than the fixed date other tests use.
    """
    today = timezone.localdate()
    client = make_client(name="Acme Ltd")
    domain = make_domain(client, name="soon.example", days_from_today=7, today=today)
    make_plan(client, plan_name="Business Hosting", days_from_today=30, today=today)
    make_domain(client, name="far.example", days_from_today=45, today=today)
    make_certificate(domain, days_from_today=0, today=today)

    response = api_client.get("/api/renewals/due/")

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 3
    rows = payload["results"]
    assert [row["item_type"] for row in rows] == ["ssl_certificate", "domain", "hosting_plan"]
    assert [row["days_left"] for row in rows] == [0, 7, 30]
    assert rows[0]["client_name"] == "Acme Ltd"
    assert rows[0]["expires_on"] == today.isoformat()


def test_renewals_due_honours_the_days_parameter(api_client) -> None:
    """?days=7 excludes the 30-day item."""
    today = timezone.localdate()
    client = make_client()
    make_domain(client, name="soon.example", days_from_today=7, today=today)
    make_plan(client, plan_name="Business Hosting", days_from_today=30, today=today)

    response = api_client.get("/api/renewals/due/", {"days": 7})

    assert [row["name"] for row in response.json()["results"]] == ["soon.example"]


def test_renewals_due_is_paginated_like_the_other_lists(api_client) -> None:
    """The same envelope and 20-row page size apply to the due items."""
    today = timezone.localdate()
    client = make_client()
    for index in range(25):
        make_domain(client, name=f"due{index:02d}.example", days_from_today=7, today=today)

    response = api_client.get("/api/renewals/due/")

    payload = response.json()
    assert set(payload) == {"count", "next", "previous", "results"}
    assert payload["count"] == 25
    assert len(payload["results"]) == 20
    assert payload["next"] is not None
    assert payload["previous"] is None


def test_renewals_due_rejects_bad_days_parameters(api_client) -> None:
    """Non-numeric, negative and absurdly large windows are rejected."""
    not_a_number = api_client.get("/api/renewals/due/", {"days": "many"})
    negative = api_client.get("/api/renewals/due/", {"days": -1})
    overflowing = api_client.get("/api/renewals/due/", {"days": 10**12})

    assert not_a_number.status_code == 400
    assert "days" in not_a_number.json()
    assert negative.status_code == 400
    assert overflowing.status_code == 400
    assert "days" in overflowing.json()


def test_domain_uptime_lists_checks_newest_first(api_client) -> None:
    """The uptime action is scoped to one domain and ordered newest first."""
    domain = make_domain(make_client(), name="checked.example")
    other = make_domain(make_client(), name="other.example")
    first_check = UptimeCheck.objects.create(domain=domain, is_up=True, status_code=200)
    second_check = UptimeCheck.objects.create(domain=domain, is_up=False, error="Timeout")
    UptimeCheck.objects.create(domain=other, is_up=True, status_code=200)

    response = api_client.get(f"/api/domains/{domain.pk}/uptime/")

    assert response.status_code == 200
    ids = [row["id"] for row in response.json()["results"]]
    assert ids == [second_check.pk, first_check.pk]
    assert response.json()["results"][0]["error"] == "Timeout"


def test_domain_uptime_requires_authentication() -> None:
    """The uptime action is protected like every other endpoint."""
    domain = make_domain(make_client(), name="private.example")

    response = APIClient().get(f"/api/domains/{domain.pk}/uptime/")

    assert response.status_code == 401


def test_lists_are_paginated_twenty_per_page(api_client) -> None:
    """Twenty rows per page with count and next link."""
    for index in range(25):
        make_client(name=f"Client {index:02d}", email=f"client{index}@example.com")

    response = api_client.get("/api/clients/")

    payload = response.json()
    assert payload["count"] == 25
    assert len(payload["results"]) == 20
    assert payload["next"] is not None


def test_domain_availability_requires_authentication() -> None:
    """The availability lookup is protected like every other endpoint."""
    response = APIClient().get("/api/domains/availability/", {"domain": "example.com"})

    assert response.status_code == 401


@responses.activate
def test_domain_availability_reports_a_registered_name(api_client) -> None:
    """A registry record is reported as registered, with the input normalised."""
    responses.add(
        responses.GET,
        "https://rdap.org/domain/example.com",
        status=200,
        json={"status": ["active"]},
    )

    response = api_client.get(
        "/api/domains/availability/",
        {"domain": "https://EXAMPLE.com/pricing"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "domain": "example.com",
        "status": "registered",
        "detail": "active",
    }


@responses.activate
def test_domain_availability_reports_a_free_name(api_client) -> None:
    """RDAP's 404 becomes "available" in the API response."""
    responses.add(responses.GET, "https://rdap.org/domain/free-example.com", status=404)

    response = api_client.get("/api/domains/availability/", {"domain": "free-example.com"})

    assert response.status_code == 200
    assert response.json()["status"] == "available"


def test_domain_availability_rejects_missing_or_invalid_input(api_client) -> None:
    """A missing or impossible domain is a 400 that names the field."""
    for params in ({}, {"domain": "not a domain"}, {"domain": "example"}):
        response = api_client.get("/api/domains/availability/", params)

        assert response.status_code == 400
        assert "domain" in response.json()


def test_reminder_log_rows_are_created_by_the_service_not_the_api(api_client) -> None:
    """The API exposes renewals but never records a reminder itself."""
    client = make_client()
    make_domain(client, name="api.example", days_from_today=7, today=timezone.localdate())

    api_client.get("/api/renewals/due/")

    assert ReminderLog.objects.count() == 0
