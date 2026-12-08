"""Serializers that turn tracker models and service results into JSON."""

from __future__ import annotations

from rest_framework import serializers

from tracker.models import Client, Domain, HostingPlan, SSLCertificate, UptimeCheck


class ClientSerializer(serializers.ModelSerializer):
    """Client contact details."""

    class Meta:
        model = Client
        fields = ["id", "name", "email", "phone", "created_at"]
        read_only_fields = ["created_at"]


class DomainSerializer(serializers.ModelSerializer):
    """A tracked domain."""

    class Meta:
        model = Domain
        fields = ["id", "client", "name", "registrar", "auto_renew", "expires_on"]


class HostingPlanSerializer(serializers.ModelSerializer):
    """A hosting subscription."""

    class Meta:
        model = HostingPlan
        fields = [
            "id",
            "client",
            "domain",
            "plan_name",
            "price",
            "currency",
            "status",
            "expires_on",
        ]


class SSLCertificateSerializer(serializers.ModelSerializer):
    """A TLS certificate belonging to a domain."""

    class Meta:
        model = SSLCertificate
        fields = ["id", "domain", "issuer", "expires_on"]


class UptimeCheckSerializer(serializers.ModelSerializer):
    """One recorded uptime probe."""

    class Meta:
        model = UptimeCheck
        fields = ["id", "domain", "checked_at", "status_code", "response_ms", "is_up", "error"]
        read_only_fields = fields


class DueItemSerializer(serializers.Serializer):
    """A renewable item expiring soon, as returned by /api/renewals/due/.

    ``client`` is flattened into ``client_id`` and ``client_name`` so the payload
    stays one flat row per item.
    """

    item_type = serializers.CharField()
    item_id = serializers.IntegerField()
    name = serializers.CharField()
    client_id = serializers.IntegerField()
    client_name = serializers.CharField()
    expires_on = serializers.DateField()
    days_left = serializers.IntegerField()
