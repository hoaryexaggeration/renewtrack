"""Email clients a summary of what is about to expire.

A reminder window means "expires in exactly N days".  Each send is recorded in
``ReminderLog``, so running the command every day still sends exactly one email
per item per window.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from django.conf import settings
from django.core.mail import send_mail

from tracker.models import ReminderLog
from tracker.services.renewals import DueItem, collect_items_for_window, resolution_date


@dataclass(frozen=True)
class ReminderResult:
    """What one reminder run did, for the command's summary output."""

    emails_sent: int
    items_reminded: int
    items_skipped: int
    dry_run: bool
    recipients: list[str] = field(default_factory=list)


def describe_days(days: int) -> str:
    """Return a readable day count, e.g. ``"1 day"`` or ``"7 days"``."""
    return f"{days} day" if days == 1 else f"{days} days"


def build_reminder_body(client_name: str, entries: Sequence[tuple[int, DueItem]]) -> str:
    """Build the plain-text email body listing one client's due items."""
    lines = [
        f"Hello {client_name},",
        "",
        "The following items are coming up for renewal:",
        "",
    ]
    for window, item in entries:
        lines.append(
            f"- {item.name} ({item.item_type}) expires on "
            f"{item.expires_on.isoformat()}, in {describe_days(window)}"
        )
    lines.extend(
        [
            "",
            "Reply to this email if you would like us to renew or change anything.",
            "",
            "The RenewTrack team",
        ]
    )
    return "\n".join(lines)


def send_renewal_reminders(
    windows: Iterable[int] = (30, 7),
    today: date | None = None,
    dry_run: bool = False,
) -> ReminderResult:
    """Email each client one summary of the items due in ``windows``.

    Items already present in ``ReminderLog`` for the same window are skipped.
    With ``dry_run`` nothing is emailed and nothing is recorded, but the
    addresses that would have received a message are reported.
    """
    window_list = sorted(set(windows))
    if not window_list:
        raise ValueError("at least one reminder window is required")
    if any(window <= 0 for window in window_list):
        raise ValueError("reminder windows must be positive whole numbers of days")

    reference = resolution_date(today)
    pending: dict[int, list[tuple[int, DueItem]]] = defaultdict(list)
    skipped = 0

    for window in window_list:
        for item in collect_items_for_window(window, reference):
            already_sent = ReminderLog.objects.filter(
                item_type=item.item_type,
                item_id=item.item_id,
                days_before=window,
            ).exists()
            if already_sent:
                skipped += 1
                continue
            pending[item.client_id].append((window, item))

    items_reminded = sum(len(entries) for entries in pending.values())
    recipients = sorted(entries[0][1].client_email for entries in pending.values())

    if dry_run:
        return ReminderResult(
            emails_sent=0,
            items_reminded=items_reminded,
            items_skipped=skipped,
            dry_run=True,
            recipients=recipients,
        )

    emails_sent = 0
    for entries in pending.values():
        client = entries[0][1]
        send_mail(
            subject="Renewals due soon",
            message=build_reminder_body(client.client_name, entries),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[client.client_email],
        )
        ReminderLog.objects.bulk_create(
            [
                ReminderLog(
                    client_id=item.client_id,
                    item_type=item.item_type,
                    item_id=item.item_id,
                    days_before=window,
                )
                for window, item in entries
            ]
        )
        emails_sent += 1

    return ReminderResult(
        emails_sent=emails_sent,
        items_reminded=items_reminded,
        items_skipped=skipped,
        dry_run=False,
        recipients=recipients,
    )
