"""Find domains, hosting plans and certificates that are about to expire.

Both the API endpoint and the reminder command read through this module, so the
definition of "due" exists in exactly one place.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from django.utils import timezone

from tracker.models import Domain, HostingPlan, ReminderLog, SSLCertificate

# A renewal window longer than ten years is never meaningful, and an unbounded
# value would overflow date arithmetic (a ValueError deep inside timedelta).
MAX_WINDOW_DAYS: Final[int] = 3650


@dataclass(frozen=True)
class DueItem:
    """One renewable item plus the client details needed to report or email it."""

    item_type: str
    item_id: int
    name: str
    client_id: int
    client_name: str
    client_email: str
    expires_on: date
    days_left: int


def resolution_date(today: date | None = None) -> date:
    """Return ``today`` when given, otherwise the current local date."""
    return today or timezone.localdate()


def collect_due_renewals(days: int, today: date | None = None) -> list[DueItem]:
    """Return every item expiring between ``today`` and ``today + days``.

    Items that already expired are not included; ``Renewable.is_expired`` answers
    that question.  The list is sorted by expiry date, then item type, then name.
    """
    if not 0 <= days <= MAX_WINDOW_DAYS:
        raise ValueError(f"days must be between 0 and {MAX_WINDOW_DAYS}")

    reference = resolution_date(today)
    return _collect_between(reference, reference + timedelta(days=days), reference)


def collect_items_for_window(days_before: int, today: date | None = None) -> list[DueItem]:
    """Return only the items expiring exactly ``days_before`` days from ``today``.

    A reminder window means "expires in exactly 7 days", which is what makes one
    ``ReminderLog`` row per (item, window) enough to prevent duplicates.  The
    window is filtered out of :func:`collect_due_renewals`, so both callers share
    one query and one notion of "due".
    """
    if not 0 <= days_before <= MAX_WINDOW_DAYS:
        raise ValueError(f"days_before must be between 0 and {MAX_WINDOW_DAYS}")

    reference = resolution_date(today)
    return [
        item
        for item in collect_due_renewals(days_before, reference)
        if item.days_left == days_before
    ]


def _collect_between(first_day: date, last_day: date, reference: date) -> list[DueItem]:
    """Gather every renewable item expiring in the inclusive range.

    ``reference`` is the date days are counted from, so ``days_left`` is always
    measured against the caller's ``today`` and never against the system clock.
    """
    items: list[DueItem] = []

    domains = Domain.objects.select_related("client").filter(
        expires_on__gte=first_day, expires_on__lte=last_day
    )
    for domain in domains:
        items.append(
            DueItem(
                item_type=ReminderLog.ItemType.DOMAIN,
                item_id=domain.pk,
                name=domain.name,
                client_id=domain.client_id,
                client_name=domain.client.name,
                client_email=domain.client.email,
                expires_on=domain.expires_on,
                days_left=(domain.expires_on - reference).days,
            )
        )

    plans = HostingPlan.objects.select_related("client").filter(
        expires_on__gte=first_day, expires_on__lte=last_day
    )
    for plan in plans:
        items.append(
            DueItem(
                item_type=ReminderLog.ItemType.HOSTING_PLAN,
                item_id=plan.pk,
                name=plan.plan_name,
                client_id=plan.client_id,
                client_name=plan.client.name,
                client_email=plan.client.email,
                expires_on=plan.expires_on,
                days_left=(plan.expires_on - reference).days,
            )
        )

    certificates = SSLCertificate.objects.select_related("domain__client").filter(
        expires_on__gte=first_day, expires_on__lte=last_day
    )
    for certificate in certificates:
        items.append(
            DueItem(
                item_type=ReminderLog.ItemType.SSL_CERTIFICATE,
                item_id=certificate.pk,
                name=certificate.domain.name,
                client_id=certificate.domain.client_id,
                client_name=certificate.domain.client.name,
                client_email=certificate.domain.client.email,
                expires_on=certificate.expires_on,
                days_left=(certificate.expires_on - reference).days,
            )
        )

    items.sort(key=lambda item: (item.expires_on, item.item_type, item.name))
    return items
