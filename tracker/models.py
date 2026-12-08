"""Database models for RenewTrack.

Expiry arithmetic lives on the ``Renewable`` abstract base class so domains,
hosting plans and certificates all answer the same questions the same way.
Every helper accepts ``today`` so tests never depend on the real clock.
"""

from __future__ import annotations

from datetime import date

from django.db import models
from django.utils import timezone


class Renewable(models.Model):
    """Abstract base for anything with an expiry date."""

    expires_on = models.DateField()

    class Meta:
        abstract = True

    def days_until_expiry(self, today: date | None = None) -> int:
        """Return whole days from ``today`` until ``expires_on``.

        The result is negative when the item has already expired and zero when
        it expires today.
        """
        reference = today or timezone.localdate()
        return (self.expires_on - reference).days

    def is_expired(self, today: date | None = None) -> bool:
        """Return True when the item expired before ``today``."""
        return self.days_until_expiry(today) < 0

    def is_due_within(self, days: int, today: date | None = None) -> bool:
        """Return True when the item expires today or within the next ``days`` days.

        Items that already expired are not "due": they are reported separately by
        ``is_expired``.
        """
        remaining = self.days_until_expiry(today)
        return 0 <= remaining <= days


class Client(models.Model):
    """A customer of the hosting company."""

    name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        """Return the client name for admin and log output."""
        return self.name


class Domain(Renewable):
    """A domain name registered on behalf of a client."""

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="domains")
    name = models.CharField(max_length=253, unique=True)
    registrar = models.CharField(max_length=200)
    auto_renew = models.BooleanField(default=False)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        """Return the domain name."""
        return self.name


class HostingPlan(Renewable):
    """A hosting subscription belonging to a client."""

    class Status(models.TextChoices):
        """Lifecycle states of a hosting plan."""

        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"
        CANCELLED = "cancelled", "Cancelled"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="hosting_plans")
    domain = models.ForeignKey(
        Domain,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hosting_plans",
    )
    plan_name = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="KES")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)

    def __str__(self) -> str:
        """Return the plan name."""
        return self.plan_name


class SSLCertificate(Renewable):
    """A TLS certificate installed on one of the tracked domains."""

    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="ssl_certificates")
    issuer = models.CharField(max_length=200)

    def __str__(self) -> str:
        """Return the domain the certificate belongs to."""
        return f"Certificate for {self.domain.name}"


class ReminderLog(models.Model):
    """Record of one reminder already sent, so a window is never reminded twice."""

    class ItemType(models.TextChoices):
        """The kinds of renewable item a reminder can mention."""

        DOMAIN = "domain", "Domain"
        HOSTING_PLAN = "hosting_plan", "Hosting plan"
        SSL_CERTIFICATE = "ssl_certificate", "SSL certificate"

    client = models.ForeignKey(Client, on_delete=models.CASCADE, related_name="reminder_logs")
    item_type = models.CharField(max_length=32, choices=ItemType.choices)
    item_id = models.PositiveIntegerField()
    days_before = models.PositiveIntegerField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item_type", "item_id", "days_before"],
                name="unique_reminder_per_item_and_window",
            )
        ]

    def __str__(self) -> str:
        """Summarise the log entry for admin and log output."""
        return f"{self.item_type} #{self.item_id} at {self.days_before} days"


class UptimeCheck(models.Model):
    """One HTTP probe of one domain."""

    domain = models.ForeignKey(Domain, on_delete=models.CASCADE, related_name="uptime_checks")
    checked_at = models.DateTimeField(auto_now_add=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response_ms = models.PositiveIntegerField(null=True, blank=True)
    is_up = models.BooleanField()
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-checked_at", "-id"]

    def __str__(self) -> str:
        """Summarise the probe for admin and log output."""
        state = "up" if self.is_up else "down"
        return f"{self.domain.name} {state} at {self.checked_at:%Y-%m-%d %H:%M}"
