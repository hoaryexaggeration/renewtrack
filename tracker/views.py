"""HTTP layer for the tracker API.

Every view only parses the request, calls a service or the ORM, and formats the
response.  Expiry logic and reminder rules live in ``tracker.services``.
"""

from __future__ import annotations

from dataclasses import asdict

from django.db.models import QuerySet
from rest_framework import generics, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tracker import query_params, services
from tracker.models import Client, Domain, HostingPlan, SSLCertificate
from tracker.serializers import (
    ClientSerializer,
    DomainSerializer,
    DueItemSerializer,
    HostingPlanSerializer,
    SSLCertificateSerializer,
    UptimeCheckSerializer,
)
from tracker.services.renewals import DueItem


class ClientViewSet(viewsets.ModelViewSet):
    """Create, read, update and delete clients."""

    queryset = Client.objects.all()
    serializer_class = ClientSerializer


class DomainViewSet(viewsets.ModelViewSet):
    """Create, read, update and delete domains.

    Supports ``?client=<id>`` and ``?expires_before=<YYYY-MM-DD>``.
    """

    serializer_class = DomainSerializer

    def get_queryset(self) -> QuerySet[Domain]:
        """Return domains narrowed by the optional client and expiry filters."""
        domains = Domain.objects.select_related("client")
        client_id = query_params.parse_client_id(self.request)
        if client_id is not None:
            domains = domains.filter(client_id=client_id)
        expires_before = query_params.parse_expires_before(self.request)
        if expires_before is not None:
            domains = domains.filter(expires_on__lt=expires_before)
        return domains

    @action(detail=True, methods=["get"])
    def uptime(self, request: Request, pk: str | None = None) -> Response:
        """List this domain's uptime checks, newest first."""
        domain = self.get_object()
        checks = domain.uptime_checks.all()
        page = self.paginate_queryset(checks)
        serializer = UptimeCheckSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class HostingPlanViewSet(viewsets.ModelViewSet):
    """Create, read, update and delete hosting plans.

    Supports ``?client=<id>`` and ``?expires_before=<YYYY-MM-DD>``.
    """

    serializer_class = HostingPlanSerializer

    def get_queryset(self) -> QuerySet[HostingPlan]:
        """Return plans narrowed by the optional client and expiry filters."""
        plans = HostingPlan.objects.select_related("client").order_by("plan_name")
        client_id = query_params.parse_client_id(self.request)
        if client_id is not None:
            plans = plans.filter(client_id=client_id)
        expires_before = query_params.parse_expires_before(self.request)
        if expires_before is not None:
            plans = plans.filter(expires_on__lt=expires_before)
        return plans


class SSLCertificateViewSet(viewsets.ModelViewSet):
    """Create, read, update and delete SSL certificates."""

    queryset = SSLCertificate.objects.select_related("domain").order_by("domain__name")
    serializer_class = SSLCertificateSerializer


class RenewalsDueView(generics.ListAPIView):
    """Read-only list of everything expiring within the next ``days`` days.

    Uses DRF's default pagination, so the response is the same ``count`` / ``next``
    / ``previous`` / ``results`` envelope as the model list endpoints.
    """

    serializer_class = DueItemSerializer

    def get_queryset(self) -> list[DueItem]:
        """Return due domains, hosting plans and certificates for one window."""
        days = query_params.parse_days(self.request)
        return services.renewals.collect_due_renewals(days)


class DomainAvailabilityView(APIView):
    """Say whether a domain name is already registered.

    ``GET /api/domains/availability/?domain=example.com`` returns
    ``{"domain", "status", "detail"}`` where status is ``registered``,
    ``available`` or ``unknown``.
    """

    def get(self, request: Request) -> Response:
        """Normalise the name, ask the registry, and return the answer."""
        raw_domain = request.query_params.get("domain", "")
        try:
            result = services.availability.check_availability(raw_domain)
        except ValueError as exc:
            raise ValidationError({"domain": str(exc)}) from exc
        return Response(asdict(result))
