from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework import viewsets

from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page

from apps.venues.pagination import StandardResultsSetPagination
from django_filters.rest_framework import DjangoFilterBackend

from apps.venues.models import (
    Venue,
    VenueCategory,
    Amenity,
)

from apps.venues.serializers import (
    VenueListSerializer,
    VenueDetailSerializer,
    VenueCategorySerializer,
    AmenitySerializer,
)

from apps.venues.filters import VenueFilter
from rest_framework.response import Response
from rest_framework.views import APIView


class VenueCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    """Allows owners to fetch available categories when creating a venue."""
    queryset = VenueCategory.objects.filter(is_active=True)
    serializer_class = VenueCategorySerializer
    permission_classes = [AllowAny]

class AmenityViewSet(viewsets.ReadOnlyModelViewSet):
    """Allows owners to fetch available amenities."""
    queryset = Amenity.objects.filter(is_active=True)
    serializer_class = AmenitySerializer
    permission_classes = [AllowAny]

class VenueListView(
    generics.ListAPIView
):

    queryset = Venue.objects.filter(
        status="APPROVED",
        is_active=True,
    )

    serializer_class = VenueListSerializer

    permission_classes = [AllowAny]

    filter_backends = [
        DjangoFilterBackend
    ]

    filterset_class = VenueFilter
    pagination_class = StandardResultsSetPagination

    # @method_decorator(cache_page(60 * 5))
    # def dispatch(self, *args, **kwargs):
    #     return super().dispatch(*args, **kwargs)

class VenueDetailView(
    generics.RetrieveAPIView
):

    queryset = Venue.objects.filter(
        status="APPROVED"
    )

    serializer_class = VenueDetailSerializer

    permission_classes = [AllowAny]



