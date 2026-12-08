"""URL routes for the tracker API."""

from __future__ import annotations

from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from tracker import views

router = DefaultRouter()
router.register("clients", views.ClientViewSet, basename="client")
router.register("domains", views.DomainViewSet, basename="domain")
router.register("hosting-plans", views.HostingPlanViewSet, basename="hostingplan")
router.register("ssl-certificates", views.SSLCertificateViewSet, basename="sslcertificate")

urlpatterns = [
    path("token/", obtain_auth_token, name="api-token"),
    path("renewals/due/", views.RenewalsDueView.as_view(), name="renewals-due"),
    # Declared before the router so "availability" is not read as a domain id.
    path(
        "domains/availability/",
        views.DomainAvailabilityView.as_view(),
        name="domain-availability",
    ),
    path("", include(router.urls)),
]
