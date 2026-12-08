"""Tests for the RDAP domain availability check.

``responses`` replaces the network, so these tests run offline while the real
service code - URL building, status handling and error mapping - executes.
"""

from __future__ import annotations

import socket

import pytest
import requests
import responses

from tracker.services.availability import (
    RDAP_BASE_URL,
    check_availability,
    normalize_domain,
)

RDAP_URL = RDAP_BASE_URL + "example.com"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("example.com", "example.com"),
        ("  EXAMPLE.COM  ", "example.com"),
        ("https://example.com/pricing?ref=1", "example.com"),
        ("example.com:443", "example.com"),
        ("example.com.", "example.com"),
        ("sub.example.co.uk", "sub.example.co.uk"),
    ],
)
def test_normalize_domain_accepts_what_people_paste(raw: str, expected: str) -> None:
    """Pasted URLs, ports, capitals and trailing dots all reduce to a name."""
    assert normalize_domain(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "   ", "example", "exa mple.com", "-example.com", "example..com", "example_.com"],
)
def test_normalize_domain_rejects_impossible_names(raw: str) -> None:
    """Anything that is not a domain is refused with a readable message."""
    with pytest.raises(ValueError):
        normalize_domain(raw)


@responses.activate
def test_registry_record_means_registered() -> None:
    """A 200 with a lifecycle status means somebody owns the name."""
    responses.add(
        responses.GET,
        RDAP_URL,
        status=200,
        json={"ldhName": "EXAMPLE.COM", "status": ["active"]},
    )

    result = check_availability("example.com")

    assert result.domain == "example.com"
    assert result.status == "registered"
    assert result.detail == "active"


@responses.activate
def test_registry_record_without_status_still_means_registered() -> None:
    """A record we cannot summarise is still a record."""
    responses.add(responses.GET, RDAP_URL, status=200, json={"ldhName": "EXAMPLE.COM"})

    result = check_availability("example.com")

    assert result.status == "registered"
    assert result.detail == "The registry has a record of it."


@responses.activate
def test_not_found_means_available() -> None:
    """RDAP's 404 is the standard "no registration" answer."""
    responses.add(responses.GET, RDAP_URL, status=404, json={"errorCode": 404})

    result = check_availability("example.com")

    assert result.status == "available"
    assert result.detail == "No registration record found."


@responses.activate
def test_server_error_is_unknown_not_available() -> None:
    """An upstream failure must never be reported as a free domain."""
    responses.add(responses.GET, RDAP_URL, status=503)

    result = check_availability("example.com")

    assert result.status == "unknown"
    assert "503" in result.detail


@responses.activate
def test_timeout_is_unknown() -> None:
    """A registry that does not answer gives an honest "unknown"."""
    responses.add(responses.GET, RDAP_URL, body=requests.exceptions.Timeout("slow"))

    result = check_availability("example.com")

    assert result.status == "unknown"
    assert result.detail == "Timed out while asking the registry."


class _RetryError(Exception):
    """Stands in for urllib3's retry error, which keeps the cause in ``reason``."""

    def __init__(self, reason: BaseException) -> None:
        super().__init__("max retries exceeded")
        self.reason = reason


@responses.activate
def test_dns_failure_is_reported_as_a_dns_failure() -> None:
    """A name that does not resolve is named as such, like the uptime probe does."""
    retry = _RetryError(socket.gaierror(-2, "Name or service not known"))
    error = requests.exceptions.ConnectionError(retry)
    error.__context__ = retry
    responses.add(responses.GET, RDAP_URL, body=error)

    result = check_availability("example.com")

    assert result.status == "unknown"
    assert result.detail == "DNS lookup failed while asking the registry."


@responses.activate
def test_invalid_input_is_refused_before_any_network_call() -> None:
    """Bad input raises ValueError and never reaches the registry."""
    with pytest.raises(ValueError):
        check_availability("not a domain")

    assert len(responses.calls) == 0
