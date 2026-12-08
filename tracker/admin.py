"""Admin registration for every tracker model.

The admin is used to add test data by hand and to eyeball what the commands
produced, so each list view shows the columns that matter for that model.
"""

from __future__ import annotations

from django.contrib import admin

from tracker.models import (
    Client,
    Domain,
    HostingPlan,
    ReminderLog,
    SSLCertificate,
    UptimeCheck,
)


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    """Clients, searchable by name and email."""

    list_display = ["name", "email", "phone", "created_at"]
    search_fields = ["name", "email"]
    list_filter = ["created_at"]
    readonly_fields = ["created_at"]


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    """Domains, searchable, filterable by registrar and auto-renew."""

    list_display = ["name", "client", "registrar", "expires_on", "auto_renew"]
    search_fields = ["name", "registrar", "client__name"]
    list_filter = ["auto_renew", "registrar"]
    list_select_related = ["client"]


@admin.register(HostingPlan)
class HostingPlanAdmin(admin.ModelAdmin):
    """Hosting plans, filterable by status and currency."""

    list_display = ["plan_name", "client", "domain", "price", "currency", "status", "expires_on"]
    search_fields = ["plan_name", "client__name", "domain__name"]
    list_filter = ["status", "currency"]
    list_select_related = ["client", "domain"]


@admin.register(SSLCertificate)
class SSLCertificateAdmin(admin.ModelAdmin):
    """Certificates, searchable by domain and issuer."""

    list_display = ["__str__", "domain", "issuer", "expires_on"]
    search_fields = ["domain__name", "issuer"]
    list_filter = ["issuer"]
    list_select_related = ["domain"]


@admin.register(ReminderLog)
class ReminderLogAdmin(admin.ModelAdmin):
    """Sent reminders, newest first, filterable by window and type."""

    list_display = ["client", "item_type", "item_id", "days_before", "sent_at"]
    search_fields = ["client__name", "client__email"]
    list_filter = ["item_type", "days_before"]
    list_select_related = ["client"]
    readonly_fields = ["sent_at"]


@admin.register(UptimeCheck)
class UptimeCheckAdmin(admin.ModelAdmin):
    """Uptime probes, newest first, filterable by up/down."""

    list_display = ["domain", "checked_at", "is_up", "status_code", "response_ms", "error"]
    search_fields = ["domain__name", "error"]
    list_filter = ["is_up"]
    list_select_related = ["domain"]
    readonly_fields = ["checked_at"]
