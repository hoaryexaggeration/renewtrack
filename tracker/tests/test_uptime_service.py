"""Tests for the uptime probe: success, HTTP errors and network failures.

``responses`` intercepts ``requests`` at the transport level, so the real
service code runs and only the network is replaced.
"""

from __future__ import annotations

import socket

import pytest
import requests
import responses

from tracker.models import UptimeCheck
from tracker.services.uptime import build_url, check_domain, record_uptime
from tracker.tests.factories import make_client, make_domain

pytestmark = pytest.mark.django_db

PROBE_URL = "https://acme.example"


@pytest.fixture
def domain():
    """A saved domain whose name matches PROBE_URL."""
    return make_domain(make_client(), name="acme.example")


def test_build_url_adds_https_when_missing() -> None:
    """A bare domain name is probed over https."""
    assert build_url("acme.example") == PROBE_URL
    assert build_url("http://acme.example") == "http://acme.example"


@responses.activate
def test_successful_response_is_up_with_status_and_timing(domain) -> None:
    """A 200 response records the status code and a measured duration."""
    responses.add(responses.GET, PROBE_URL, status=200, body="hello")

    result = check_domain(domain)

    assert result.is_up is True
    assert result.status_code == 200
    assert result.response_ms is not None
    assert result.response_ms >= 0
    assert result.error == ""


@responses.activate
def test_redirect_counts_as_up(domain) -> None:
    """3xx means the server answered, so the domain is up."""
    responses.add(responses.GET, PROBE_URL, status=301)

    result = check_domain(domain)

    assert result.is_up is True
    assert result.status_code == 301


@responses.activate
def test_server_error_is_down_but_records_the_code(domain) -> None:
    """A 500 response is stored as down with the code kept for diagnosis."""
    responses.add(responses.GET, PROBE_URL, status=500)

    result = check_domain(domain)

    assert result.is_up is False
    assert result.status_code == 500
    assert result.response_ms is not None


@responses.activate
def test_client_error_is_down(domain) -> None:
    """A 404 means the site is not serving, so the domain is down."""
    responses.add(responses.GET, PROBE_URL, status=404)

    result = check_domain(domain)

    assert result.is_up is False
    assert result.status_code == 404


@responses.activate
def test_timeout_is_down_with_a_timeout_error(domain) -> None:
    """A timeout is reported as down, with the reason stored."""
    responses.add(responses.GET, PROBE_URL, body=requests.exceptions.Timeout("too slow"))

    result = check_domain(domain, timeout=10)

    assert result.is_up is False
    assert result.status_code is None
    assert result.error == "Timed out"


@responses.activate
def test_ssl_error_is_down_with_an_ssl_error(domain) -> None:
    """An invalid certificate is a distinct, recognisable failure."""
    responses.add(responses.GET, PROBE_URL, body=requests.exceptions.SSLError("bad chain"))

    result = check_domain(domain)

    assert result.is_up is False
    assert result.error == "SSL certificate error"


@responses.activate
def test_connection_error_is_down(domain) -> None:
    """A refused connection is reported as a connection error, not a DNS one."""
    responses.add(
        responses.GET, PROBE_URL, body=requests.exceptions.ConnectionError("connection refused")
    )

    result = check_domain(domain)

    assert result.is_up is False
    assert result.error == "Connection failed"


class _RetryError(Exception):
    """Stands in for urllib3's retry error, which keeps the cause in ``reason``."""

    def __init__(self, reason: BaseException) -> None:
        super().__init__("max retries exceeded")
        self.reason = reason


@responses.activate
def test_unresolvable_host_is_a_dns_failure(domain) -> None:
    """A name that does not resolve reads as a DNS failure, not a generic one.

    The chain mirrors what requests and urllib3 really raise: a ConnectionError
    whose context is a retry error, whose ``reason`` holds the socket.gaierror.
    """
    retry = _RetryError(socket.gaierror(-2, "Name or service not known"))
    error = requests.exceptions.ConnectionError(retry)
    error.__context__ = retry
    responses.add(responses.GET, PROBE_URL, body=error)

    result = check_domain(domain)

    assert result.is_up is False
    assert result.error == "DNS lookup failed"


@responses.activate
def test_dns_failure_is_stored_with_its_reason(domain) -> None:
    """The readable DNS reason survives being saved as an UptimeCheck."""
    retry = _RetryError(socket.gaierror(-2, "Name or service not known"))
    error = requests.exceptions.ConnectionError(retry)
    error.__cause__ = retry
    responses.add(responses.GET, PROBE_URL, body=error)

    saved = record_uptime(domain)

    assert saved.is_up is False
    assert saved.error == "DNS lookup failed"


@responses.activate
def test_other_request_errors_still_do_not_crash(domain) -> None:
    """Any other requests failure becomes a down result instead of raising."""
    responses.add(
        responses.GET, PROBE_URL, body=requests.exceptions.RequestException("odd failure")
    )

    result = check_domain(domain)

    assert result.is_up is False
    assert result.error == "Request failed"


@responses.activate
def test_record_uptime_saves_the_check(domain) -> None:
    """The probe result is persisted against the domain."""
    responses.add(responses.GET, PROBE_URL, status=204)

    check = record_uptime(domain)

    assert UptimeCheck.objects.count() == 1
    saved = UptimeCheck.objects.get()
    assert check.pk == saved.pk
    assert saved.domain == domain
    assert saved.is_up is True
    assert saved.status_code == 204
    assert saved.response_ms is not None
    assert saved.error == ""


@responses.activate
def test_record_uptime_saves_the_failure_reason(domain) -> None:
    """A failed probe is still stored, with its error text."""
    responses.add(
        responses.GET, PROBE_URL, body=requests.exceptions.ConnectionError("name not known")
    )

    saved = record_uptime(domain)

    assert saved.is_up is False
    assert saved.status_code is None
    assert saved.error == "Connection failed"
