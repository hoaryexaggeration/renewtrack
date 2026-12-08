"""Small helpers that build saved model instances for tests.

These are plain functions rather than fixtures so each test can read exactly
what it creates.  Dates default to a fixed ``TODAY`` so most tests never depend
on the real clock; callers that exercise the API (which has no ``today``
argument) pass ``timezone.localdate()`` explicitly instead.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tracker.models import Client, Domain, HostingPlan, SSLCertificate

TODAY = date(2026, 3, 1)


def make_client(
    name: str = "Acme Ltd",
    email: str = "acme@example.com",
    phone: str = "+254700000000",
) -> Client:
    """Create and return a saved client."""
    return Client.objects.create(name=name, email=email, phone=phone)


def make_domain(
    client: Client,
    name: str = "acme.example",
    days_from_today: int = 7,
    registrar: str = "Example Registrar",
    auto_renew: bool = False,
    today: date = TODAY,
) -> Domain:
    """Create and return a saved domain expiring ``days_from_today`` after ``today``."""
    return Domain.objects.create(
        client=client,
        name=name,
        registrar=registrar,
        auto_renew=auto_renew,
        expires_on=today + timedelta(days=days_from_today),
    )


def make_plan(
    client: Client,
    domain: Domain | None = None,
    plan_name: str = "Business Hosting",
    days_from_today: int = 30,
    price: str = "1500.00",
    currency: str = "KES",
    status: str = HostingPlan.Status.ACTIVE,
    today: date = TODAY,
) -> HostingPlan:
    """Create and return a saved hosting plan."""
    return HostingPlan.objects.create(
        client=client,
        domain=domain,
        plan_name=plan_name,
        price=Decimal(price),
        currency=currency,
        status=status,
        expires_on=today + timedelta(days=days_from_today),
    )


def make_certificate(
    domain: Domain,
    issuer: str = "Let's Encrypt",
    days_from_today: int = 0,
    today: date = TODAY,
) -> SSLCertificate:
    """Create and return a saved SSL certificate."""
    return SSLCertificate.objects.create(
        domain=domain,
        issuer=issuer,
        expires_on=today + timedelta(days=days_from_today),
    )
