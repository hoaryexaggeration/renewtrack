"""Django command: probe tracked domains and store their uptime."""

from __future__ import annotations

import math
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from tracker.models import Domain
from tracker.services import uptime


class Command(BaseCommand):
    """Check every tracked domain, or just the one named with --domain."""

    help = "Make an HTTP GET to each tracked domain and store an UptimeCheck."

    def add_arguments(self, parser: CommandParser) -> None:
        """Declare the --timeout and --domain options."""
        parser.add_argument(
            "--timeout",
            type=float,
            default=10.0,
            help="Seconds to wait for each domain before giving up (default: 10).",
        )
        parser.add_argument(
            "--domain",
            dest="domain",
            default=None,
            help="Only check this exact domain name.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Probe the selected domains and print one line per domain plus a total."""
        timeout = float(options["timeout"])
        # ``nan`` and ``inf`` parse as floats but are not usable timeouts; without
        # this check they surface as ValueError/OverflowError from requests.
        if not math.isfinite(timeout) or timeout <= 0:
            raise CommandError("--timeout must be a finite number greater than zero.")

        domains = Domain.objects.all()
        only_domain = options["domain"]
        if only_domain:
            domains = domains.filter(name=only_domain)
            if not domains.exists():
                raise CommandError(f"No tracked domain named {only_domain!r}.")

        checks = [uptime.record_uptime(domain, timeout=timeout) for domain in domains]

        for check in checks:
            state = "UP" if check.is_up else "DOWN"
            detail = check.error or f"HTTP {check.status_code}"
            self.stdout.write(f"{check.domain.name}: {state} ({detail})")

        up_count = sum(1 for check in checks if check.is_up)
        self.stdout.write(
            f"Checked {len(checks)} domain(s): {up_count} up, {len(checks) - up_count} down."
        )
