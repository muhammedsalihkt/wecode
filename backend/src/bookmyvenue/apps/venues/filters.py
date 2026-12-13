import math
from django.db.models import Q, F, ExpressionWrapper, FloatField, Exists, OuterRef, Count, Subquery, IntegerField, Sum, Case, When, Value, ExpressionWrapper
from django.db.models.functions import Radians, Cos, Sin, ASin, Sqrt, Power, Coalesce, ExtractHour, ExtractMinute, Greatest
from django_filters import rest_framework as filters
from .models import Venue,VenueBlockedPeriod,VenueUnit, VenueFixedSlot
from apps.bookings.models import BookingUnit # Make sure to import your booking model!
from django.utils import timezone
import datetime

class VenueFilter(filters.FilterSet):
    # 1. Global Search Bar (Matches your React UI)
    search = filters.CharFilter(method="filter_global_search")

    # 2. Location
    city = filters.CharFilter(field_name="city", lookup_expr="icontains")

    # 3. Category/Type
    categories_name = filters.NumberFilter(field_name="category__id")

    # 4. Rating
    min_rating = filters.NumberFilter(field_name="average_rating", lookup_expr="gte")
    
    # 5. Price Range (Notice distinct=True to prevent duplicate venues)
    min_price = filters.NumberFilter(field_name="units__pricing__base_price", lookup_expr="gte", distinct=True)
    max_price = filters.NumberFilter(field_name="units__pricing__base_price", lookup_expr="lte", distinct=True)

    # 6. Capacity
    min_capacity = filters.NumberFilter(method="filter_capacity")

    # 7. Availability (Dates)
    available_date = filters.DateFilter(method="filter_availability")

    lat = filters.NumberFilter(method="filter_nearby")
    lng = filters.NumberFilter(method="filter_nearby")
    radius = filters.NumberFilter(method="filter_nearby")

    class Meta:
        model = Venue
        fields = ["city",'categories', "is_featured"]

    def filter_nearby(self, queryset, name, value):
        lat = self.data.get('lat')
        lng = self.data.get('lng')
        radius = self.data.get('radius')

        if not (lat and lng and radius):
            return queryset
        if name != 'radius': 
            return queryset

        lat = float(lat)
        lng = float(lng)
        radius = float(radius)

        # --- NEW: Bounding Box Pre-Filter ---
        # 1 degree of latitude is roughly 111 kilometers
        lat_delta = radius / 111.0
        # 1 degree of longitude varies based on latitude
        lon_delta = radius / (111.0 * math.cos(math.radians(lat)))

        queryset = queryset.filter(
            latitude__gte=lat - lat_delta,
            latitude__lte=lat + lat_delta,
            longitude__gte=lng - lon_delta,
            longitude__lte=lng + lon_delta
        )
        # ------------------------------------

        # Now do the heavy math ONLY on the venues inside the square!
        dlat = Radians(F('latitude') - lat)
        dlon = Radians(F('longitude') - lng)
        a = Power(Sin(dlat / 2), 2) + Cos(Radians(lat)) * Cos(Radians(F('latitude'))) * Power(Sin(dlon / 2), 2)
        c = 2 * ASin(Sqrt(a))
        distance_expr = 6371 * c

        return queryset.annotate(
            distance=ExpressionWrapper(distance_expr, output_field=FloatField())
        ).filter(distance__lte=radius).order_by('distance')

    def filter_global_search(self, queryset, name, value):
        """Searches Venue Name, City, and Address at the same time."""
        return queryset.filter(
            Q(name__icontains=value) | 
            Q(city__icontains=value) | 
            Q(address_line_1__icontains=value)
        ).distinct()

    def filter_capacity(self, queryset, name, value):
        """Finds venues that have AT LEAST ONE unit that can hold the requested capacity."""
        return queryset.filter(units__capacity__gte=value).distinct()

    def filter_availability(self, queryset, name, value):
        target_date = value
        today = timezone.localtime().date()
        current_time = timezone.localtime().time()

        # 1. Past Dates
        if target_date < today:
            return queryset.none()

        # 2. Base Active Units
        good_units = VenueUnit.objects.filter(is_active=True, status="ACTIVE")

        # 3. Operating Hours Check
        good_units = good_units.filter(
            operating_hours__day_of_week=target_date.weekday(),
            operating_hours__is_closed=False
        )

        # 4. Same-Day Expiration Check
        if target_date == today:
            # If the venue closes in less than 30 minutes from right now, hide it
            thirty_mins_from_now = (timezone.localtime() + datetime.timedelta(minutes=30)).time()
            midnight = datetime.time(0, 0)
            
            good_units = good_units.exclude(
                ~Q(operating_hours__closing_time=midnight) &
                Q(operating_hours__closing_time__lte=thirty_mins_from_now)
            )

        # 5. Exclude Fully Booked FULL_DAY units
        full_day_bookings = BookingUnit.objects.filter(
            venue_unit=OuterRef('pk'),
            start_datetime__date=target_date,
            booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
        )
        good_units = good_units.exclude(
            Exists(full_day_bookings),
            booking_policy__booking_mode="FULL_DAY",
        )

        # 6. Exclude Manually Blocked units
        blocked = VenueBlockedPeriod.objects.filter(
            venue_unit=OuterRef('pk'),
            start_datetime__date=target_date
        )
        good_units = good_units.exclude(Exists(blocked))

        # 7. Exclude Fully Booked FIXED_SLOT units
        slots_count_sq = VenueFixedSlot.objects.filter(
            venue_unit=OuterRef('pk'), 
            is_active=True
        ).values('venue_unit').annotate(c=Count('id')).values('c')

        fixed_bookings_count_sq = BookingUnit.objects.filter(
            venue_unit=OuterRef('pk'),
            start_datetime__date=target_date,
            booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
        ).values('venue_unit').annotate(c=Count('id')).values('c')

        good_units = good_units.annotate(
            total_slots=Coalesce(Subquery(slots_count_sq, output_field=IntegerField()), 0),
            todays_fixed_bookings=Coalesce(Subquery(fixed_bookings_count_sq, output_field=IntegerField()), 0)
        )

        good_units = good_units.exclude(
            booking_policy__booking_mode="FIXED_SLOT",
            total_slots__gt=0, 
            todays_fixed_bookings__gte=F('total_slots')
        )

        # 8. Exclude Fully Booked HOURLY units (With Elapsed Time Logic)
        hourly_bookings = BookingUnit.objects.filter(
            venue_unit=OuterRef('pk'),
            start_datetime__date=target_date,
            booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
        )
        
        # If searching for today, ignore past bookings from earlier in the day
        if target_date == today:
            hourly_bookings = hourly_bookings.filter(end_datetime__gt=timezone.now())

        hourly_duration_sq = hourly_bookings.values('venue_unit').annotate(
            total_dur=Sum('duration_minutes')
        ).values('total_dur')

        hourly_count_sq = hourly_bookings.values('venue_unit').annotate(
            b_count=Count('id')
        ).values('b_count')

        # Get the current time in minutes (0 if we are searching a future date)
        current_h = current_time.hour if target_date == today else 0
        current_m = current_time.minute if target_date == today else 0

        good_units = good_units.annotate(
            booked_mins=Coalesce(Subquery(hourly_duration_sq, output_field=IntegerField()), 0),
            booking_count=Coalesce(Subquery(hourly_count_sq, output_field=IntegerField()), 0),
            buffer_mins=Coalesce(F('booking_policy__buffer_minutes'), 0),
            
            # Convert times into total minutes from midnight
            open_mins=ExpressionWrapper(
                ExtractHour('operating_hours__opening_time') * 60 + ExtractMinute('operating_hours__opening_time'), 
                output_field=IntegerField()
            ),
            close_mins=ExpressionWrapper(
                Case(
                    When(operating_hours__closing_time=datetime.time(0, 0), then=Value(1440)), 
                    default=ExtractHour('operating_hours__closing_time') * 60 + ExtractMinute('operating_hours__closing_time')
                ),
                output_field=IntegerField()
            ),
            current_mins=Value(current_h * 60 + current_m, output_field=IntegerField())
        ).annotate(
            # The "Effective" Opening time is either the real opening time, or right now (whichever is greater).
            effective_open_mins=Greatest(F('open_mins'), F('current_mins'))
        ).annotate(
            # Calculate exactly how many minutes are left in the day
            remaining_open_minutes=ExpressionWrapper(
                F('close_mins') - F('effective_open_mins'),
                output_field=IntegerField()
            ),
            # Calculate consumed minutes
            total_consumed_minutes=ExpressionWrapper(
                F('booked_mins') + (F('booking_count') * F('buffer_mins') * 2),
                output_field=IntegerField()
            )
        )

        # Exclude if the consumed time eats up the remaining time leaving less than 30 mins
        good_units = good_units.exclude(
            booking_policy__booking_mode="HOURLY",
            total_consumed_minutes__gte=(F('remaining_open_minutes') - 29)
        )

        # 9. Return venues containing AT LEAST ONE Good Unit
        return queryset.filter(units__in=good_units).distinct()