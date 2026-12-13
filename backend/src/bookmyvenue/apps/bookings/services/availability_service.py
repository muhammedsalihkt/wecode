from datetime import datetime, timedelta
from django.utils import timezone
from django.db.models import Q
from django.core.cache import cache

from apps.venues.models import (
    VenueUnit,
    VenueBlockedPeriod,
)

from apps.bookings.models import (
    BookingUnit,
    # BookingHold,
)

from apps.bookings.exceptions import (
    SlotAlreadyBooked,
    VenueClosed,
    BufferTimeViolation,
    BookingPolicyViolation,
    VenueBlocked,
    BookingHoldExists,
    InvalidBookingTime,
)


class AvailabilityService:
        
    @staticmethod
    def validate_venue_unit(venue_unit):

        if not venue_unit.is_active:
            raise ValueError(
                "Venue unit is inactive."
            )

        if venue_unit.status != "ACTIVE":
            raise ValueError(
                "Venue unit is unavailable."
            )

        if not venue_unit.venue.is_active:
            raise ValueError(
                "Venue is inactive."
            )

        if venue_unit.venue.status != "APPROVED":
            raise ValueError(
                "Venue is not approved."
            )
        
    @staticmethod
    def validate_operating_hours(
        venue_unit,
        start_datetime,
        end_datetime,
    ):
        # 1. Convert the incoming UTC datetimes to Local Time
        local_start = timezone.localtime(start_datetime)
        local_end = timezone.localtime(end_datetime)

        # 2. Use the local time for the weekday check
        day = local_start.weekday()

        operating_hour = venue_unit.operating_hours.filter(
            day_of_week=day
        ).first()

        if operating_hour is None:
            raise VenueClosed()

        if operating_hour.is_closed:
            raise VenueClosed()

        # 3. Use the local time for the opening/closing checks
        if local_start.time() < operating_hour.opening_time:
            raise ValueError("Before opening time.")

        # Midnight (00:00:00) is a special case for closing time, 
        # but otherwise, just check if it's strictly greater.
        if operating_hour.closing_time != datetime.strptime("00:00", "%H:%M").time():
            if local_end.time() > operating_hour.closing_time:
                raise ValueError("After closing time.")
        
    @staticmethod
    def validate_booking_policy(
        venue_unit,
        start_datetime,
        end_datetime,
    ):
        policy = venue_unit.booking_policy

        # 1. Advance Booking Check (Applies to all modes)
        booking_date = start_datetime.date()
        max_date = (
            datetime.now().date()
            + timedelta(days=policy.advance_booking_days)
        )
        if booking_date > max_date:
            raise ValueError("Advance booking limit exceeded.")

        # 2. Hourly Mode Check
        # if policy.booking_mode == "HOURLY":
        #     duration = (end_datetime - start_datetime).total_seconds() / 60
        #     if duration < policy.minimum_duration_minutes:
        #         raise BookingPolicyViolation(
        #             detail=f"Minimum booking duration is {policy.minimum_duration_minutes} minutes."
        #         )
        #     if duration > policy.maximum_duration_minutes:
        #         raise BookingPolicyViolation(
        #             detail=f"Maximum booking duration is {policy.maximum_duration_minutes} minutes."
        #         )

        # 3. Fixed Slot Mode Check
        elif policy.booking_mode == "FIXED_SLOT":
            req_start_time = start_datetime.time()
            req_end_time = end_datetime.time()
            
            # Check if the requested times match an explicit fixed slot created by the owner
            valid_slot_exists = venue_unit.fixed_slots.filter(
                start_time=req_start_time,
                end_time=req_end_time,
                is_active=True
            ).exists()
            
            if not valid_slot_exists:
                raise ValueError("Invalid times selected. Must match an available predefined slot.")
                
        # (For FULL_DAY, we just bypass duration math entirely since they get the whole day)
        
    @staticmethod
    def validate_blocked_period(
        venue_unit,
        start_datetime,
        end_datetime,
    ):

        blocked = VenueBlockedPeriod.objects.filter(
            venue_unit=venue_unit,
            start_datetime__lt=end_datetime,
            end_datetime__gt=start_datetime,
        ).exists()

        if blocked:
            raise ValueError(
                "Venue is blocked."
            )
        
    @staticmethod
    def validate_booking_hold(venue_unit, start_datetime, end_datetime, exclude_hold_id=None):
        cache_key = f"venue_unit_{venue_unit.id}_holds"
        active_holds = cache.get(cache_key, [])
        now_ts = timezone.now().timestamp()

        for hold in active_holds:
            if hold["expires_at"] > now_ts:
                # IMPORTANT: Skip the hold if it belongs to the current checkout!
                if exclude_hold_id and hold["id"] == str(exclude_hold_id):
                    continue 

                # Check for overlap against other people's holds
                if (start_datetime.timestamp() < hold["end_datetime"] and 
                    end_datetime.timestamp() > hold["start_datetime"]):
                   return ValueError("Someone is currently booking this slot.")
        
    @staticmethod
    def validate_existing_booking(
        venue_unit,
        start_datetime,
        end_datetime,
    ):

        exists = BookingUnit.objects.filter(

            venue_unit=venue_unit,

            booking__status__in=[
                "PENDING_PAYMENT",
                "CONFIRMED",
            ],

            start_datetime__lt=end_datetime,

            end_datetime__gt=start_datetime,

        ).exists()

        if exists:
            raise SlotAlreadyBooked()

    @staticmethod
    def validate_buffer(
        venue_unit,
        start_datetime,
        end_datetime,
    ):
        policy = venue_unit.booking_policy
        buffer_td = timedelta(minutes=policy.buffer_minutes)

        # Mathematical Overlap Check: 
        # (Existing Start < Requested End + Buffer) AND (Existing End + Buffer > Requested Start)
        overlapping = BookingUnit.objects.filter(
            venue_unit=venue_unit,
            booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
        ).filter(
            start_datetime__lt=end_datetime + buffer_td,
            end_datetime__gt=start_datetime - buffer_td
        ).exists()

        if overlapping:
            raise BufferTimeViolation(
                detail="The selected time slot, including required buffer cleaning times, overlaps with an existing booking."
            )

    @classmethod
    def check_availability(
        cls,
        venue_unit,
        start_datetime,
        end_datetime,
        exclude_hold_id=None,
    ):

        cls.validate_venue_unit(
            venue_unit
        )

        cls.validate_operating_hours(
            venue_unit,
            start_datetime,
            end_datetime,
        )

        cls.validate_booking_policy(
            venue_unit,
            start_datetime,
            end_datetime,
        )

        cls.validate_blocked_period(
            venue_unit,
            start_datetime,
            end_datetime,
        )

        cls.validate_booking_hold(
            venue_unit,
            start_datetime,
            end_datetime,
            exclude_hold_id,
        )

        cls.validate_existing_booking(
            venue_unit,
            start_datetime,
            end_datetime,
        )

        cls.validate_buffer(
            venue_unit,
            start_datetime,
            end_datetime,
        )

        return True
    
    