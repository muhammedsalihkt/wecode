from rest_framework import viewsets, permissions
from rest_framework.parsers import MultiPartParser, FormParser

from apps.venues.models import (
    VenueCategory, Amenity, Venue, VenueImage, VenueAmenity,
    VenueUnit, VenueBookingPolicy, VenueOperatingHour,
    VenueBlockedPeriod, VenueRule, VenueUnitPricing,VenueFixedSlot
)
from apps.venues.serializers import (
    VenueCategorySerializer, AmenitySerializer, VenueListSerializer,
    VenueDetailSerializer, VenueCreateSerializer, VenueUpdateSerializer,
    VenueImageSerializer, VenueImageCreateSerializer, VenueRuleSerializer,
    VenueUnitDetailSerializer, VenueUnitCreateSerializer,
    VenueUnitPricingSerializerCreate, VenueBookingPolicyCreateSerializer,
    VenueOperatingHourCreateSerializer, VenueBlockedPeriodSerializer,VenueFixedSlotSerializer
)



# ---------------------------------------------------------
# Core Venue Management Views
# ---------------------------------------------------------
class VenueViewSet(viewsets.ModelViewSet):
    """Handles CRUD for Venues, restricted to the logged-in owner."""
    permission_classes = [permissions.IsAuthenticated]
    
    
    def get_queryset(self):

        if hasattr(self.request.user, "owner_profile"):
        # SECURITY: Only return venues belonging to the logged-in owner
            return Venue.objects.filter(owner=self.request.user.owner_profile)

    def get_serializer_class(self):
        if self.action == 'list':
            return VenueDetailSerializer
        elif self.action == 'retrieve':
            return VenueDetailSerializer
        elif self.action == 'create':
            return VenueCreateSerializer
        elif self.action in ['update', 'partial_update']:
            return VenueUpdateSerializer
        return VenueDetailSerializer

class VenueImageViewSet(viewsets.ModelViewSet):
    """Handles image uploads for a venue."""
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = (MultiPartParser, FormParser) # Necessary for image uploads

    def get_queryset(self):
        return VenueImage.objects.filter(venue__owner=self.request.user.owner_profile)

    def get_serializer_class(self):
        if self.action == 'create':
            return VenueImageCreateSerializer
        return VenueImageSerializer

class VenueRuleViewSet(viewsets.ModelViewSet):
    """Handles rules associated with a venue."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = VenueRuleSerializer

    def get_queryset(self):
        return VenueRule.objects.filter(venue__owner=self.request.user.owner_profile)

# ---------------------------------------------------------
# Unit & Pricing Management Views
# ---------------------------------------------------------
class VenueUnitViewSet(viewsets.ModelViewSet):
    """Handles CRUD for bookable units within a venue."""
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return VenueUnit.objects.filter(venue__owner=self.request.user.owner_profile)

    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return VenueUnitCreateSerializer
        return VenueUnitDetailSerializer

class VenueUnitPricingViewSet(viewsets.ModelViewSet):
    """Handles pricing configurations for units."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = VenueUnitPricingSerializerCreate

    def get_queryset(self):
        return VenueUnitPricing.objects.filter(venue_unit__venue__owner=self.request.user.owner_profile)

class VenueBookingPolicyViewSet(viewsets.ModelViewSet):
    """Handles booking policies (hourly/full day) for units."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = VenueBookingPolicyCreateSerializer

    def get_queryset(self):
        return VenueBookingPolicy.objects.filter(venue_unit__venue__owner=self.request.user.owner_profile)

class VenueOperatingHourViewSet(viewsets.ModelViewSet):
    """Handles operating hours for units."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = VenueOperatingHourCreateSerializer

    def get_queryset(self):
        return VenueOperatingHour.objects.filter(venue_unit__venue__owner=self.request.user.owner_profile)

class VenueBlockedPeriodViewSet(viewsets.ModelViewSet):
    """Handles blocking out dates (e.g., maintenance) for units."""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = VenueBlockedPeriodSerializer

    def get_queryset(self):
        return VenueBlockedPeriod.objects.filter(venue_unit__venue__owner=self.request.user.owner_profile)



class OwnerAmenityViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = AmenitySerializer

    def get_queryset(self):
        # Only show amenities created by this specific owner
        return Amenity.objects.filter(
            created_by=self.request.user.owner_profile
        )
    
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user.owner_profile)



class VenueFixedSlotViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing fixed time slots for a venue unit.
    """
    serializer_class = VenueFixedSlotSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Base queryset ordered by start time as per model Meta
        queryset = VenueFixedSlot.objects.all()
        
        # Allows optional filtering by venue_unit via query parameters
        venue_unit = self.request.query_params.get('venue_unit')
        if venue_unit:
            queryset = queryset.filter(venue_unit=venue_unit)
            
        return queryset




