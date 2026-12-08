"""Django command: check whether a domain name is already registered."""

from __future__ import annotations

import math
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from tracker.services import availability


class Command(BaseCommand):
    """Look one domain name up in the public RDAP registry data."""

    help = "Report whether a domain is registered, available, or could not be checked."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the domain argument and the --timeout option."""
        parser.add_argument("domain", help="Domain to check, for example example.com.")
        parser.add_argument(
            "--timeout",
            type=float,
            default=10.0,
            help="Seconds to wait for the registry before giving up (default: 10).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Print the status, and fail the command when the answer is unknown."""
        timeout = float(options["timeout"])
        if not math.isfinite(timeout) or timeout <= 0:
            raise CommandError("--timeout must be a finite number greater than zero.")

        try:
            result = availability.check_availability(options["domain"], timeout=timeout)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc

        if result.status == "unknown":
            raise CommandError(f"{result.domain}: {result.detail}")
        self.stdout.write(f"{result.domain}: {result.status.upper()} ({result.detail})")
