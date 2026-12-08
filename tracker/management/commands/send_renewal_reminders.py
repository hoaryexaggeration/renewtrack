"""Django command: email clients about the renewals coming up."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from tracker.services import reminders


class Command(BaseCommand):
    """Send one summary email per client for each requested reminder window."""

    help = "Email clients a summary of items expiring in the given day windows."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the --days and --dry-run options."""
        parser.add_argument(
            "--days",
            action="append",
            type=int,
            dest="days",
            default=None,
            help="Reminder window in days; repeat for several (default: 30 and 7).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be sent without emailing or recording anything.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Run the reminder pass and print a summary."""
        windows = options["days"] or [30, 7]
        dry_run = bool(options["dry_run"])

        try:
            result = reminders.send_renewal_reminders(windows=windows, dry_run=dry_run)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        prefix = "Dry run - " if result.dry_run else ""
        self.stdout.write(f"{prefix}emails sent: {result.emails_sent}")
        self.stdout.write(f"{prefix}items reminded: {result.items_reminded}")
        self.stdout.write(f"items skipped (already reminded): {result.items_skipped}")
        if result.dry_run:
            if result.recipients:
                self.stdout.write("would email:")
                for email in result.recipients:
                    self.stdout.write(f"  {email}")
            else:
                self.stdout.write("would email: nobody")
