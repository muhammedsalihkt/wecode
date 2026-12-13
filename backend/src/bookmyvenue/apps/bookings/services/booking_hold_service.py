import uuid
from datetime import datetime, timezone as dt_timezone
from django.core.cache import cache
from django.utils import timezone
from django.db import transaction
from django.contrib.auth import get_user_model

from apps.venues.models import VenueUnit
from apps.bookings.exceptions import BookingHoldExists
from .availability_service import AvailabilityService

User = get_user_model()

class HoldDTO:
    """Mimics the Django Model so other services don't break."""
    def __init__(self, data):
        self.id = data["id"]
        self.start_datetime = datetime.fromtimestamp(data["start_datetime"], tz=dt_timezone.utc)
        self.end_datetime = datetime.fromtimestamp(data["end_datetime"], tz=dt_timezone.utc)
        self.expires_at = datetime.fromtimestamp(data["expires_at"], tz=dt_timezone.utc)
        self._customer_id = data["customer_id"]
        self._venue_unit_id = data["venue_unit_id"]

    @property
    def customer(self):
        return User.objects.get(id=self._customer_id)

    @property
    def venue_unit(self):
        return VenueUnit.objects.get(id=self._venue_unit_id)


class BookingHoldService:
    HOLD_DURATION_SECONDS = 600  # 10 minutes

    @classmethod
    @transaction.atomic
    def create_hold(cls, customer, venue_unit, start_datetime, end_datetime):
        # 1. Lock the DB row temporarily to serialize requests
        venue_unit = (
            venue_unit.__class__.objects
            .select_for_update()
            .get(pk=venue_unit.pk)
        )

        # 2. Check strict DB availability (Bookings, Blocked Periods)
        AvailabilityService.check_availability(
            venue_unit=venue_unit,
            start_datetime=start_datetime,
            end_datetime=end_datetime,
        )

        # 3. Check Redis for overlapping Holds
        cache_key = f"venue_unit_{venue_unit.id}_holds"
        active_holds = cache.get(cache_key, [])
        now_ts = timezone.now().timestamp()

        # Clean expired holds from the list & check overlaps
        valid_holds = []
        for hold in active_holds:
            if hold["expires_at"] < now_ts:
                continue # Skip expired
                
            valid_holds.append(hold)
            
            # Mathematical overlap check
            if (start_datetime.timestamp() < hold["end_datetime"] and 
                end_datetime.timestamp() > hold["start_datetime"]):
                raise BookingHoldExists(detail="Someone is currently booking this slot.")

        # 4. Create the new hold data
        hold_id = str(uuid.uuid4())
        expires_at = now_ts + cls.HOLD_DURATION_SECONDS

        new_hold = {
            "id": hold_id,
            "customer_id": customer.id,
            "venue_unit_id": venue_unit.id,
            "start_datetime": start_datetime.timestamp(),
            "end_datetime": end_datetime.timestamp(),
            "expires_at": expires_at,
        }
        valid_holds.append(new_hold)

        # 5. Save list back to Redis (TTL matches the longest hold)
        cache.set(cache_key, valid_holds, timeout=cls.HOLD_DURATION_SECONDS)

        # 6. Save individual hold for fast O(1) lookup during payment callback
        cache.set(f"hold_{hold_id}", new_hold, timeout=cls.HOLD_DURATION_SECONDS)

        return HoldDTO(new_hold)

    @staticmethod
    def get_hold(hold_id):
        # Redis automatically returns None if the TTL expired!
        data = cache.get(f"hold_{hold_id}")
        if data:
            return HoldDTO(data)
        return None

    @staticmethod
    def is_expired(booking_hold):
        # A safety check, though Redis usually handles this by returning None
        return booking_hold.expires_at < timezone.now()

    @staticmethod
    def release_hold(booking_hold):
        cache.delete(f"hold_{booking_hold.id}")



        

    @staticmethod
    def is_slot_held(venue_unit_id, check_datetime):
        """
        Check if a given datetime falls inside any active hold for a venue unit.
        """
        cache_key = f"venue_unit_{venue_unit_id}_holds"
        active_holds = cache.get(cache_key, [])
        now_ts = timezone.now().timestamp()
        print(1)
        print(active_holds)
        for hold in active_holds:
            # Skip expired holds
            # print(f"hold{hold["expires_at"]}now{now_ts}")
            print(f"start{hold["start_datetime"]}end{hold['end_datetime']}")
            if hold["expires_at"] < now_ts:
                print(2)
                continue

            # Check if the given datetime falls inside the hold window
            if (hold["start_datetime"] <= check_datetime.timestamp() <= hold["end_datetime"]):
                print(3)
                return True  # A hold exists for this datetime

        return False  # No active hold overlaps