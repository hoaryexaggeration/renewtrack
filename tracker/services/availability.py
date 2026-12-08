"""Ask the domain registries whether a name is already taken.

The check uses RDAP (Registration Data Access Protocol): a plain HTTPS+JSON
version of WHOIS published by the registries themselves.  ``rdap.org`` is a free
bootstrap service that forwards each lookup to the registry responsible for that
ending, so this project needs no API key and no extra library.

The answer is one of three words:

* ``registered`` - someone owns the name
* ``available``  - the registry has no record of it, so it can be bought
* ``unknown``    - the lookup itself failed, so we honestly do not know
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import requests.exceptions

from tracker.services.uptime import is_dns_failure

RDAP_BASE_URL = "https://rdap.org/domain/"

# One part of a domain name: letters, digits and hyphens, not starting or ending
# with a hyphen, at most 63 characters (the DNS limit).
_LABEL_RE = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


@dataclass(frozen=True)
class AvailabilityResult:
    """What the registry said about one domain name."""

    domain: str
    status: str
    detail: str = ""


def normalize_domain(raw: str) -> str:
    """Turn user input into a bare lowercase domain name.

    Accepts what people actually paste - ``https://Example.com/pricing``,
    ``example.com:443``, a trailing dot - and rejects anything that is not a
    plausible domain.  Raises ``ValueError`` with a message suitable for an API
    error response.
    """
    candidate = raw.strip().lower()
    if "://" in candidate:
        candidate = candidate.split("://", 1)[1]
    candidate = candidate.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    host, _, port = candidate.partition(":")
    if port.isdigit():
        candidate = host
    candidate = candidate.rstrip(".")

    if not candidate:
        raise ValueError("Enter a domain such as example.com.")
    if len(candidate) > 253:
        raise ValueError("Domain names are at most 253 characters long.")
    labels = candidate.split(".")
    if len(labels) < 2:
        raise ValueError("Include the ending, for example example.com.")
    if not all(_LABEL_RE.match(label) for label in labels):
        raise ValueError("Use only letters, digits, hyphens and dots, for example example.com.")
    return candidate


def describe_registration(response: requests.Response) -> str:
    """Summarise an RDAP record as a short human sentence fragment.

    Registries put the lifecycle state in ``status`` (for example ``active`` or
    ``client transfer prohibited``).  Anything unexpected falls back to a plain
    "the registry has a record of it".
    """
    try:
        payload = response.json()
    except ValueError:
        return "The registry has a record of it."
    if not isinstance(payload, dict):
        return "The registry has a record of it."
    statuses = payload.get("status")
    if isinstance(statuses, list) and statuses:
        return ", ".join(str(item) for item in statuses)
    return "The registry has a record of it."


def check_availability(raw_domain: str, timeout: float = 10.0) -> AvailabilityResult:
    """Look ``raw_domain`` up in the registries and report its status.

    A 404 from RDAP means "no such registration", which is the standard signal
    for a free name.  Network problems, rate limits and unexpected answers are
    reported as ``unknown`` instead of pretending the name is free.
    """
    domain = normalize_domain(raw_domain)
    url = RDAP_BASE_URL + domain
    try:
        response = requests.get(
            url,
            timeout=timeout,
            headers={"Accept": "application/rdap+json"},
        )
    except requests.exceptions.Timeout:
        return AvailabilityResult(domain, "unknown", "Timed out while asking the registry.")
    except requests.exceptions.SSLError:
        return AvailabilityResult(domain, "unknown", "SSL certificate error.")
    except requests.exceptions.ConnectionError as exc:
        reason = "DNS lookup failed" if is_dns_failure(exc) else "Connection failed"
        return AvailabilityResult(domain, "unknown", f"{reason} while asking the registry.")
    except requests.exceptions.RequestException:
        return AvailabilityResult(domain, "unknown", "Request failed.")

    if response.status_code == 200:
        return AvailabilityResult(domain, "registered", describe_registration(response))
    if response.status_code == 404:
        return AvailabilityResult(domain, "available", "No registration record found.")
    return AvailabilityResult(
        domain,
        "unknown",
        f"The registry answered HTTP {response.status_code}.",
    )
