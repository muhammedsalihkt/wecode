from rest_framework import serializers
from django.db.models import Min

from .models import (
    VenueCategory,
    Amenity,
    Venue,
    VenueImage,
    VenueAmenity,
    VenueUnit,
    VenueBookingPolicy,
    VenueOperatingHour,
    VenueBlockedPeriod,
    VenueRule,
    VenueUnitPricing,
    VenueFixedSlot,
)

class VenueCategorySerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueCategory
        fields = "__all__"

class AmenitySerializer(serializers.ModelSerializer):

    class Meta:
        model = Amenity
        fields = "__all__"

        read_only_fields = ['created_by']

class VenueImageSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueImage
        fields = (
            "id",
            "image",
            "caption",
            "is_cover",
            "display_order",
        )

class VenueRuleSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueRule
        fields = (
            "id",
            "venue",
            "title",
            "description",
        )

class VenueUnitPricingSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueUnitPricing
        fields = (
            "id",
            "base_price",
            "security_deposit",
            "advance_payment_percentage",
        )

class VenueOperatingHourSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueOperatingHour
        fields = (
            "id",
            "day_of_week",
            "opening_time",
            "closing_time",
            "is_closed",
        )

class VenueBookingPolicySerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueBookingPolicy
        fields = (
            "id",
            "booking_mode",
            "minimum_duration_minutes",
            "maximum_duration_minutes",
            "buffer_minutes",
            "advance_booking_days",
        )

class VenueBlockedPeriodSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueBlockedPeriod
        fields = (
            "id",
            "venue_unit",
            "start_datetime",
            "end_datetime",
            "reason",
        )

class VenueFixedSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenueFixedSlot
        fields = ("id", "venue_unit", "start_time", "end_time", "is_active")

class VenueUnitDetailSerializer(serializers.ModelSerializer):

    pricing = VenueUnitPricingSerializer(
        read_only=True
    )

    booking_policy = VenueBookingPolicySerializer(
        read_only=True
    )

    operating_hours = VenueOperatingHourSerializer(
        many=True,
        read_only=True
    )
    fixed_slots = VenueFixedSlotSerializer(many=True, read_only=True)

    class Meta:
        model = VenueUnit

        fields = (
            "id",
            "venue",
            "name",
            "description",
            "capacity",
            "status",
            "is_active",
            "pricing",
            "booking_policy",
            "operating_hours",
            "fixed_slots",
        )

class VenueAmenitySerializer(serializers.ModelSerializer):

    amenity_name = serializers.CharField(
        source="amenity.name",
        read_only=True
    )

    class Meta:
        model = VenueAmenity

        fields = (
            "id",
            "amenity",
            "amenity_name",
        )

class VenueListSerializer(serializers.ModelSerializer):
    # 1. Fix the M2M Categories display
    categories_name = serializers.SerializerMethodField()

    cover_image = serializers.SerializerMethodField()

    # 2. Rename to starting_price and use a method field
    starting_price = serializers.SerializerMethodField()

    class Meta:
        model = Venue
        fields = (
            "id",
            "name",
            "slug",
            "city",
            "district",
            "latitude",
            "longitude",
            "average_rating",
            "total_reviews",
            "categories_name", 
            "cover_image",
            "starting_price", # Updated field name
        )

    def get_categories_name(self, obj):
        # Since categories is a ManyToMany field, we fetch all names and join them
        # Example output: "Banquet Hall, Outdoor Garden"
        return ", ".join(obj.categories.values_list('name', flat=True))

    def get_starting_price(self, obj):
        # Find the absolute lowest base_price across all units in this venue
        min_price = obj.units.aggregate(
            lowest_price=Min('pricing__base_price')
        )['lowest_price']
        
        return min_price

    def get_cover_image(self, obj):
        image = obj.images.filter(is_cover=True).first()
        if image:
            return image.image.url
        return None

class VenueDetailSerializer(serializers.ModelSerializer):

    categories = VenueCategorySerializer(
        read_only=True,
        many = True
    )

    images = VenueImageSerializer(
        many=True,
        read_only=True
    )

    rules = VenueRuleSerializer(
        many=True,
        read_only=True
    )

    units = VenueUnitDetailSerializer(
        many=True,
        read_only=True
    )

    amenities = serializers.SerializerMethodField()

    class Meta:
        model = Venue

        fields = (
            "id",
            "name",
            "slug",
            "description",
            "city",
            "district",
            "country",
            "landmark",
            "postal_code",
            "address_line_1",
            "address_line_2",
            "latitude",
            "longitude",
            "average_rating",
            "total_reviews",
            'is_active',
            "categories",
            "images",
            "rules",
            "units",
            "amenities",
        )

    def get_amenities(self, obj):
        return [
            amenity.amenity.name
            for amenity in obj.venueamenity_set.all()
        ]
    
class VenueCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        exclude = (
            "owner",
            "status",
            "approved_at",
            "approved_by",
            "average_rating",
            "total_reviews",
        )

    def create(self, validated_data):
        # 1. Pop categories (Real ManyToManyField)
        categories_data = validated_data.pop('categories', [])
        
        # 2. Grab amenities (Custom intermediate model) from raw request
        amenities_data = self.initial_data.get('amenities', [])
        validated_data.pop('amenities', None) # Prevent model assignment errors

        # 3. Create the Venue
        user = self.context["request"].user
        venue = Venue.objects.create(
            owner=user.owner_profile,
            **validated_data
        )

        # 4. Set Categories using Django's built-in .set() method
        if categories_data:
            venue.categories.set(categories_data)

        # 5. Create the Custom VenueAmenity records
        for amenity_id in amenities_data:
            VenueAmenity.objects.create(venue=venue, amenity_id=amenity_id)

        return venue
    

class VenueUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        exclude = (
            "owner",
            "approved_at",
            "approved_by",
        )

    def update(self, instance, validated_data):
        # 1. Pop categories (Real ManyToManyField)
        categories_data = validated_data.pop('categories', None)
        
        # 2. Grab amenities (Custom intermediate model) from raw request
        amenities_data = self.initial_data.get('amenities', None)
        validated_data.pop('amenities', None) 

        # 3. Safely update all the standard Venue fields
        instance = super().update(instance, validated_data)

        # 4. Update Categories if provided
        if categories_data is not None:
            instance.categories.set(categories_data)

        # 5. Update Amenities if provided
        if amenities_data is not None:
            # Delete the old amenity connections for this venue
            VenueAmenity.objects.filter(venue=instance).delete()
            
            # Create the new connections
            for amenity_id in amenities_data:
                VenueAmenity.objects.create(venue=instance, amenity_id=amenity_id)

        return instance

class VenueApprovalSerializer(serializers.ModelSerializer):

    class Meta:
        model = Venue

        fields = (
            "status",
            "rejection_reason",
        )

class VenueUnitCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model = VenueUnit

        fields = (
            "id",
            "venue",
            "name",
            "description",
            "capacity",
            "status",
            "is_active",
        )

class VenueUnitPricingSerializerCreate(
    serializers.ModelSerializer
):

    class Meta:
        model = VenueUnitPricing
        fields = "__all__"

class VenueBookingPolicyCreateSerializer(
    serializers.ModelSerializer
):

    class Meta:
        model = VenueBookingPolicy
        fields = "__all__"

class VenueOperatingHourCreateSerializer(
    serializers.ModelSerializer
):

    class Meta:
        model = VenueOperatingHour
        fields = "__all__"

class VenueImageCreateSerializer(
    serializers.ModelSerializer
):

    class Meta:
        model = VenueImage
        fields = (
            "venue",
            "image",
            "caption",
            "is_cover",
            "display_order",
        )

    

