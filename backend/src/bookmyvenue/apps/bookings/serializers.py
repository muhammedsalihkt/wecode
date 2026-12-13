from rest_framework import serializers
from django.utils import timezone

from .models import (
    Booking,
    BookingUnit,
    # BookingHold,
    Payment,
    Refund,
    BookingStatusHistory,
    BookingNote,
)

from apps.venues.serializers import (
    VenueListSerializer,
    VenueUnitDetailSerializer,
)

class BookingUnitSerializer(serializers.ModelSerializer):

    venue_unit_name = serializers.CharField(
        source="venue_unit.name",
        read_only=True
    )

    class Meta:
        model = BookingUnit

        fields = (
            "id",
            "venue_unit",
            "venue_unit_name",
            "start_datetime",
            "end_datetime",
            "duration_minutes",
            "unit_price",
            "subtotal",
        )


class PaymentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Payment

        fields = (
            "id",
            "amount",
            "currency",
            "status",
            "razorpay_order_id",
            "razorpay_payment_id",
            "paid_at",
        )


class RefundSerializer(serializers.ModelSerializer):

    class Meta:
        model = Refund

        fields = (
            "id",
            "refund_amount",
            "reason",
            "status",
            "razorpay_refund_id",
        )


# class BookingHoldSerializer(serializers.ModelSerializer):

#     class Meta:
#         model = BookingHold

#         fields = "__all__"

#         read_only_fields = (
#             "customer",
#             "expires_at",
#         )


class BookingStatusHistorySerializer(
    serializers.ModelSerializer
):

    changed_by_name = serializers.CharField(
        source="changed_by.full_name",
        read_only=True
    )

    class Meta:
        model = BookingStatusHistory

        fields = (
            "id",
            "old_status",
            "new_status",
            "changed_by_name",
            "remarks",
            "created_at",
        )


class BookingNoteSerializer(serializers.ModelSerializer):

    author_name = serializers.CharField(
        source="author.full_name",
        read_only=True
    )

    class Meta:
        model = BookingNote

        fields = (
            "id",
            "author_name",
            "note",
            "created_at",
        )


class BookingListSerializer(serializers.ModelSerializer):

    venue_name = serializers.CharField(
        source="venue.name",
        read_only=True
    )

    cover_image = serializers.SerializerMethodField()

    booking_units = BookingUnitSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = Booking

        fields = (
            "id",
            "booking_number",
            "venue_name",
            "booking_date",
            "booking_units",
            "status",
            "total_amount",
            "cover_image",
        )

    def get_cover_image(self, obj):

        image = obj.venue.images.filter(
            is_cover=True
        ).first()

        if image:
            return image.image.url

        return None


class BookingDetailSerializer(serializers.ModelSerializer):

    venue = VenueListSerializer(
        read_only=True
    )

    booking_units = BookingUnitSerializer(
        many=True,
        read_only=True
    )

    cover_image = serializers.SerializerMethodField()

    payments = PaymentSerializer(
        many=True,
        read_only=True
    )

    status_history = BookingStatusHistorySerializer(
        many=True,
        read_only=True
    )

    refunds = serializers.SerializerMethodField()

    notes = BookingNoteSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = Booking

        fields = (
            "id",
            "booking_number",
            "venue",
            "booking_date",
            "status",
            "customer_name",
            "customer_email",
            "customer_phone",
            "special_request",
            "total_amount",
            "advance_amount",
            "remaining_amount",
            "booking_units",
            "payments",
            "refunds",
            "cover_image",
            "status_history",
            "notes",
            "created_at",
        )

    def get_refunds(self, obj):

        refunds = Refund.objects.filter(
            payment__booking=obj
        )

        return RefundSerializer(
            refunds,
            many=True
        ).data
    
    def get_cover_image(self, obj):

        image = obj.venue.images.filter(
            is_cover=True
        ).first()

        if image:
            return image.image.url

        return None




class BookingCancelSerializer(serializers.Serializer):

    cancellation_reason = serializers.CharField(
        required=True
    )

class BookingStatusUpdateSerializer(serializers.Serializer):

    status = serializers.ChoiceField(
        choices=Booking.STATUS_CHOICES
    )

    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
    )


class OwnerBookingSerializer(serializers.ModelSerializer):

    customer_name = serializers.CharField(
        source="customer.full_name",
        read_only=True
    )

    booking_units = BookingUnitSerializer(
        many=True,
        read_only=True
    )

    class Meta:
        model = Booking

        fields = (
            "id",
            "booking_number",
            "customer_name",
            "booking_units",
            "booking_date",
            "status",
            "total_amount",
            "remaining_amount",
        )


class AdminBookingSerializer(serializers.ModelSerializer):

    customer_email = serializers.CharField(
        source="customer.email",
        read_only=True
    )

    venue_name = serializers.CharField(
        source="venue.name",
        read_only=True
    )

    class Meta:
        model = Booking

        fields = "__all__"


#####

class CheckAvailabilitySerializer(serializers.Serializer):

    venue_unit = serializers.UUIDField()

    start_datetime = serializers.DateTimeField()

    end_datetime = serializers.DateTimeField()


class BookingHoldCreateSerializer(serializers.Serializer):

    venue_unit = serializers.UUIDField()

    start_datetime = serializers.DateTimeField()

    end_datetime = serializers.DateTimeField()


class CreatePaymentOrderSerializer(serializers.Serializer):

    booking_hold_id = serializers.UUIDField()

class VerifyPaymentSerializer(serializers.Serializer):

    payment_id = serializers.UUIDField()

    booking_hold_id = serializers.UUIDField()

    razorpay_order_id = serializers.CharField()

    razorpay_payment_id = serializers.CharField()

    razorpay_signature = serializers.CharField()


class CreateRefundSerializer(serializers.Serializer):

    payment_id = serializers.UUIDField()

    refund_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2
    )

    reason = serializers.CharField()




class BookingRescheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = ['start_datetime', 'end_datetime']

    def validate(self, data):
        booking = self.instance
        new_start = data.get('start_datetime', booking.start_datetime)
        new_end = data.get('end_datetime', booking.end_datetime)

        # 1. Basic Time Validation
        if new_start >= new_end:
            raise serializers.ValidationError("End time must be after the start time.")
        
        if new_start < timezone.now():
            raise serializers.ValidationError("Cannot reschedule a booking to a past date/time.")

        # 2. Strict Overlap Validation
        # Check if any CONFIRMED or PENDING booking overlaps with these new dates.
        # Logic: (Existing Start < New End) AND (Existing End > New Start)
        overlapping_bookings = Booking.objects.filter(
            venue_unit=booking.venue_unit,
            status__in=['PENDING', 'CONFIRMED'],
            start_datetime__lt=new_end,
            end_datetime__gt=new_start
        ).exclude(id=booking.id) # Exclude the current booking we are modifying!

        if overlapping_bookings.exists():
            raise serializers.ValidationError("The requested time slot is not available. It overlaps with another booking.")

        # Note: If your app has BlockedPeriods, you should add a similar query here 
        # to ensure the new dates don't overlap with a maintenance block!

        return data