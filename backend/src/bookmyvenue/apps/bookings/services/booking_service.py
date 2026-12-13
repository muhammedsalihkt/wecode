import random
import string
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.venues.models import VenueUnit

from apps.bookings.models import (
    Booking,
    BookingUnit,
    Payment,
    BookingStatusHistory,
)

from .availability_service import AvailabilityService
from .booking_hold_service import BookingHoldService

from apps.bookings.exceptions import (
    BookingHoldExists,
)

class BookingService:
    @staticmethod
    def generate_booking_number():

        while True:

            booking_number = (
                "BMV"
                + timezone.now().strftime("%Y%m%d")
                + "".join(
                    random.choices(
                        string.digits,
                        k=6
                    )
                )
            )

            if not Booking.objects.filter(
                booking_number=booking_number
            ).exists():
                return booking_number
            

    @classmethod
    @transaction.atomic
    def create_booking(
        cls,
        *,
        customer,
        venue,
        booking_hold,
        customer_name,
        customer_email,
        customer_phone,
        special_request="",
    ):
      

        if booking_hold is None:
            raise BookingHoldExists(
                detail="Booking hold not found."
            )

        if BookingHoldService.is_expired(
            booking_hold
        ):
            raise BookingHoldExists(
                detail="Booking hold expired."
            )
        
        venue_unit = (
            VenueUnit.objects
            .select_for_update()
            .get(
                pk=booking_hold.venue_unit.pk
            )
        )

        AvailabilityService.check_availability(
            venue_unit=venue_unit,
            start_datetime=booking_hold.start_datetime,
            end_datetime=booking_hold.end_datetime,
            exclude_hold_id=booking_hold.id,
        )

        pricing = venue_unit.pricing
        booking_mode = venue_unit.booking_policy.booking_mode

        # --- DYNAMIC PRICING LOGIC ---
        if booking_mode == "HOURLY":
            # 1800 seconds = 30 minutes. Calculate total 30-min blocks.
            duration_seconds = (booking_hold.end_datetime - booking_hold.start_datetime).total_seconds()
            total_blocks = Decimal(str(int(duration_seconds // 1800)))
            calculated_base_price = pricing.base_price * total_blocks
        else:
            # FULL_DAY or FIXED_SLOT
            calculated_base_price = pricing.base_price

        # Add security deposit
        total_amount = calculated_base_price + pricing.security_deposit

        # Calculate exact advance and remaining amounts using Decimal for safe math
        advance_amount = (
            total_amount
            * Decimal(pricing.advance_payment_percentage)
            / Decimal("100")
        )

        remaining_amount = total_amount - advance_amount

        booking = Booking.objects.create(

            booking_number=cls.generate_booking_number(),

            customer=customer,

            venue=venue,

            booking_type=venue_unit.booking_policy.booking_mode,

            booking_date=booking_hold.start_datetime.date(),

            total_amount=total_amount,

            advance_amount=advance_amount,

            remaining_amount=remaining_amount,

            customer_name=customer_name,

            customer_email=customer_email,

            customer_phone=customer_phone,

            special_request=special_request,

            status="CONFIRMED",
        )

        BookingUnit.objects.create(

            booking=booking,

            venue_unit=venue_unit,

            start_datetime=booking_hold.start_datetime,

            end_datetime=booking_hold.end_datetime,

            duration_minutes=int(
                (
                    booking_hold.end_datetime
                    - booking_hold.start_datetime
                ).total_seconds()
                / 60
            ),

            unit_price=calculated_base_price,

            subtotal=calculated_base_price,
        )

        BookingStatusHistory.objects.create(

            booking=booking,

            old_status="PENDING_PAYMENT",

            new_status="CONFIRMED",

            changed_by=customer,

            remarks="Booking confirmed.",
        )

        BookingHoldService.release_hold(
            booking_hold
        )

        return booking
    


    @staticmethod
    def update_status(
        booking,
        new_status,
        changed_by,
        remarks="",
    ):

        old_status = booking.status

        booking.status = new_status

        booking.save(
            update_fields=["status"]
        )

        BookingStatusHistory.objects.create(

            booking=booking,

            old_status=old_status,

            new_status=new_status,

            changed_by=changed_by,

            remarks=remarks,
        )


    @classmethod
    def complete_booking(
        cls,
        booking,
        user,
    ):

        cls.update_status(

            booking=booking,

            new_status="COMPLETED",

            changed_by=user,

            remarks="Booking completed.",
        )


    @classmethod
    def cancel_booking(
        cls,
        booking,
        cancelled_by,
        reason,
    ):

        booking.cancelled_at = timezone.now()

        booking.cancellation_reason = reason

        booking.save(
            update_fields=[
                "cancelled_at",
                "cancellation_reason",
            ]
        )

        cls.update_status(

            booking=booking,

            new_status="CANCELLED",

            changed_by=cancelled_by,

            remarks=reason,
        )


        return booking


