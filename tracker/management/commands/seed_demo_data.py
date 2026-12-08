"""Django command: create a small, realistic demo data set.

The command is safe to run more than once: clients, domains, plans and
certificates are looked up by their natural keys before being created, so a second
run only reports what already existed.  Uptime history is only added for domains
that have none yet, which keeps repeated runs from piling up fake checks.

Expiry dates are relative to today so a fresh clone gets rows that are actually due
in ``/api/renewals/due/`` instead of dates from whenever this file was written.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from tracker.models import (
    Client,
    Domain,
    HostingPlan,
    SSLCertificate,
    UptimeCheck,
)

# One row per demo client: name, email, phone.
CLIENTS: list[dict[str, str]] = [
    {
        "name": "Acme Traders Ltd",
        "email": "ops@acmetraders.co.ke",
        "phone": "+254700000001",
    },
    {
        "name": "Mzuri Safaris",
        "email": "wanjiru@mzurisafaris.co.ke",
        "phone": "+254700000002",
    },
    {
        "name": "Nairobi Law Chambers",
        "email": "clerk@nairobilaw.co.ke",
        "phone": "+254700000003",
    },
    {
        "name": "Coastline Hotels",
        "email": "it@coastlinehotels.co.ke",
        "phone": "+254700000004",
    },
]

# One row per demo domain: client name, domain, registrar, auto renew, days until expiry.
DOMAINS: list[dict[str, Any]] = [
    {
        "client": "Acme Traders Ltd",
        "name": "acmetraders.co.ke",
        "registrar": "Kenya Domains",
        "auto_renew": True,
        "expires_in": 12,
    },
    {
        "client": "Acme Traders Ltd",
        "name": "acmetraders.com",
        "registrar": "Namecheap",
        "auto_renew": False,
        "expires_in": 120,
    },
    {
        "client": "Mzuri Safaris",
        "name": "mzurisafaris.co.ke",
        "registrar": "Kenya Domains",
        "auto_renew": True,
        "expires_in": 7,
    },
    {
        "client": "Nairobi Law Chambers",
        "name": "nairobilaw.co.ke",
        "registrar": "Truehost",
        "auto_renew": False,
        "expires_in": 45,
    },
    {
        "client": "Coastline Hotels",
        "name": "coastlinehotels.co.ke",
        "registrar": "Truehost",
        "auto_renew": False,
        "expires_in": -3,
    },
]

# One row per demo plan: client name, optional domain, plan, price, currency, status, days.
PLANS: list[dict[str, Any]] = [
    {
        "client": "Acme Traders Ltd",
        "domain": "acmetraders.co.ke",
        "plan_name": "Business Hosting",
        "price": "4500.00",
        "currency": "KES",
        "status": "active",
        "expires_in": 21,
    },
    {
        "client": "Mzuri Safaris",
        "domain": "mzurisafaris.co.ke",
        "plan_name": "Starter Hosting",
        "price": "1200.00",
        "currency": "KES",
        "status": "active",
        "expires_in": 5,
    },
    {
        "client": "Nairobi Law Chambers",
        "domain": None,
        "plan_name": "VPS 4GB",
        "price": "12000.00",
        "currency": "KES",
        "status": "suspended",
        "expires_in": 60,
    },
]

# One row per demo certificate: domain, issuer, days until expiry.
CERTIFICATES: list[dict[str, Any]] = [
    {"domain": "acmetraders.co.ke", "issuer": "Let's Encrypt", "expires_in": 20},
    {"domain": "mzurisafaris.co.ke", "issuer": "Let's Encrypt", "expires_in": 7},
    {"domain": "coastlinehotels.co.ke", "issuer": "DigiCert", "expires_in": -1},
]

# Demo uptime history: (days ago, is up, status code, response time, error).
CHECKS: list[dict[str, Any]] = [
    {"days_ago": 2, "is_up": True, "status_code": 200, "response_ms": 210, "error": ""},
    {"days_ago": 1, "is_up": True, "status_code": 200, "response_ms": 190, "error": ""},
    {
        "days_ago": 0,
        "is_up": False,
        "status_code": None,
        "response_ms": None,
        "error": "Timed out",
    },
]


class Command(BaseCommand):
    """Create demo clients, domains, plans, certificates and uptime history."""

    help = "Create a small, realistic demo data set for the API and admin."

    def handle(self, *args: Any, **options: Any) -> None:
        """Create any missing demo rows and print how many were new."""
        today = timezone.localdate()
        created = {
            "clients": 0,
            "domains": 0,
            "plans": 0,
            "certificates": 0,
            "uptime checks": 0,
        }

        clients_by_name: dict[str, Client] = {}
        for row in CLIENTS:
            client, was_created = Client.objects.get_or_create(
                name=row["name"],
                defaults={"email": row["email"], "phone": row["phone"]},
            )
            clients_by_name[client.name] = client
            created["clients"] += int(was_created)

        domains_by_name: dict[str, Domain] = {}
        for row in DOMAINS:
            domain, was_created = Domain.objects.get_or_create(
                name=row["name"],
                defaults={
                    "client": clients_by_name[row["client"]],
                    "registrar": row["registrar"],
                    "auto_renew": row["auto_renew"],
                    "expires_on": today + timedelta(days=row["expires_in"]),
                },
            )
            domains_by_name[domain.name] = domain
            created["domains"] += int(was_created)

        for row in PLANS:
            domain = domains_by_name.get(row["domain"]) if row["domain"] else None
            plan, was_created = HostingPlan.objects.get_or_create(
                client=clients_by_name[row["client"]],
                plan_name=row["plan_name"],
                defaults={
                    "domain": domain,
                    "price": row["price"],
                    "currency": row["currency"],
                    "status": row["status"],
                    "expires_on": today + timedelta(days=row["expires_in"]),
                },
            )
            created["plans"] += int(was_created)

        for row in CERTIFICATES:
            certificate, was_created = SSLCertificate.objects.get_or_create(
                domain=domains_by_name[row["domain"]],
                issuer=row["issuer"],
                defaults={"expires_on": today + timedelta(days=row["expires_in"])},
            )
            created["certificates"] += int(was_created)

        # checked_at is auto_now_add, so new rows are stamped now and then
        # corrected with a queryset update, which bypasses the auto field.
        for domain in domains_by_name.values():
            if domain.uptime_checks.exists():
                continue

            for row in CHECKS:
                check = UptimeCheck.objects.create(
                    domain=domain,
                    is_up=row["is_up"],
                    status_code=row["status_code"],
                    response_ms=row["response_ms"],
                    error=row["error"],
                )
                checked_at = timezone.now() - timedelta(days=row["days_ago"])
                UptimeCheck.objects.filter(pk=check.pk).update(checked_at=checked_at)
                created["uptime checks"] += 1

        for label, count in created.items():
            self.stdout.write(f"{label}: {count} created")
        self.stdout.write(
            self.style.SUCCESS(
                "Demo data ready: "
                f"{Client.objects.count()} clients, {Domain.objects.count()} domains, "
                f"{HostingPlan.objects.count()} plans, "
                f"{SSLCertificate.objects.count()} certificates, "
                f"{UptimeCheck.objects.count()} uptime checks."
            )
        )
