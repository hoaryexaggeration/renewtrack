"""Probe domains over HTTP and store the result as an ``UptimeCheck``.

The HTTP GET uses ``requests``; the test suite answers those calls with the
``responses`` library, so no test touches the internet.
"""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass

import requests.exceptions

from tracker.models import Domain, UptimeCheck


@dataclass(frozen=True)
class UptimeResult:
    """The outcome of probing one domain."""

    is_up: bool
    status_code: int | None = None
    response_ms: int | None = None
    error: str = ""


def build_url(domain_name: str) -> str:
    """Return the URL to probe, adding ``https://`` when no scheme is given."""
    if domain_name.startswith(("http://", "https://")):
        return domain_name
    return f"https://{domain_name}"


def is_dns_failure(exc: BaseException) -> bool:
    """Return True when a connection error came from a failed name lookup.

    ``requests`` wraps urllib3, so the ``socket.gaierror`` that signals "no such
    host" sits several links down the chain: urllib3 keeps it in the ``reason``
    attribute of its retry error and also chains it as the context.  Walking both
    links finds it without depending on urllib3's class names or on message text.
    """
    seen: set[int] = set()
    pending: list[BaseException] = [exc]
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, socket.gaierror):
            return True
        linked = [current.__cause__, current.__context__]
        reason = getattr(current, "reason", None)
        if isinstance(reason, BaseException):
            linked.append(reason)
        pending.extend(item for item in linked if isinstance(item, BaseException))
    return False


def check_domain(domain: Domain, timeout: float = 10.0) -> UptimeResult:
    """Probe one domain and turn any network failure into a "down" result.

    A reachable server counts as up for 2xx and 3xx responses.  Timeouts, SSL
    errors and connection errors are reported with ``is_up=False`` and a short,
    readable reason stored in ``error``; a name that does not resolve is called
    out separately from other connection failures.  ``requests`` raises subclasses of
    ``RequestException``, and ``SSLError`` is itself a ``ConnectionError``, so the
    handlers are ordered from most to least specific.
    """
    url = build_url(domain.name)
    started = time.monotonic()
    try:
        response = requests.get(url, timeout=timeout)
    except requests.exceptions.Timeout:
        return UptimeResult(is_up=False, error="Timed out")
    except requests.exceptions.SSLError:
        return UptimeResult(is_up=False, error="SSL certificate error")
    except requests.exceptions.ConnectionError as exc:
        reason = "DNS lookup failed" if is_dns_failure(exc) else "Connection failed"
        return UptimeResult(is_up=False, error=reason)
    except requests.exceptions.RequestException:
        return UptimeResult(is_up=False, error="Request failed")

    response_ms = int((time.monotonic() - started) * 1000)
    return UptimeResult(
        is_up=200 <= response.status_code < 400,
        status_code=response.status_code,
        response_ms=response_ms,
    )


def record_uptime(domain: Domain, timeout: float = 10.0) -> UptimeCheck:
    """Probe ``domain`` and save the resulting ``UptimeCheck``."""
    result = check_domain(domain, timeout=timeout)
    return UptimeCheck.objects.create(
        domain=domain,
        status_code=result.status_code,
        response_ms=result.response_ms,
        is_up=result.is_up,
        error=result.error,
    )
