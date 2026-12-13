from datetime import datetime, timedelta,timezone as dt_timezone
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, filters
from django_filters.rest_framework import DjangoFilterBackend
import django_filters
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import NotFound, PermissionDenied
from django.core.cache import cache

from django.db.models import Sum, Count
from django.db.models.functions import TruncMonth
from django.utils import timezone

from apps.accounts.permissions import IsAdmin,IsOwner

from apps.venues.models import VenueUnit,Venue
from .models import (
    # BookingHold,
    Payment,
    Booking,
    BookingUnit,
)

from .serializers import (
    CheckAvailabilitySerializer,
    BookingHoldCreateSerializer,
    CreatePaymentOrderSerializer,
    VerifyPaymentSerializer,
    BookingDetailSerializer,
    BookingListSerializer,
    BookingCancelSerializer,
    OwnerBookingSerializer,
    BookingStatusUpdateSerializer,
    RefundSerializer,
    AdminBookingSerializer,
    PaymentSerializer,
    CreateRefundSerializer,
    BookingRescheduleSerializer,
)

from .services.availability_service import (
    AvailabilityService,
)

from .services.booking_hold_service import (
    BookingHoldService,
)

from .services.payment_service import (
    PaymentService,
)
from .services.booking_service import (
    BookingService,
)


class BookingFilter(django_filters.FilterSet):
    # Fix 1: Point to 'booking_date' which exists directly on the Booking model
    start_date = django_filters.DateFilter(field_name="booking_date", lookup_expr='gte')
    end_date = django_filters.DateFilter(field_name="booking_date", lookup_expr='lte')
    
    # Fix 2: To filter by space/unit, we must traverse the relationship
    venue_unit = django_filters.UUIDFilter(field_name="booking_units__venue_unit__id") 
    venue_name = django_filters.CharFilter(field_name="venue__name", lookup_expr='icontains')
    unit_name = django_filters.CharFilter(field_name="booking_units__venue_unit__name", lookup_expr='icontains')

    class Meta:
        model = Booking
        # Only list fields that exist directly on the model or are explicitly defined above
        fields = ['status', 'venue_unit']





class AvailabilityCalendarView(APIView):
    """
    Returns availability for a specific unit for a given date.
    Supports FULL_DAY, HOURLY, and FIXED_SLOT booking modes.
    """
    permission_classes = [] 

    def get(self, request):
        unit_id = request.query_params.get('venue_unit')
        target_date = request.query_params.get('date') 
        
        if not unit_id or not target_date:
            return Response({"error": "Missing parameters"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            unit = VenueUnit.objects.get(id=unit_id)
            policy = unit.booking_policy
            target_dt = datetime.strptime(target_date, "%Y-%m-%d").date()

            # Fetch existing bookings for this date
            existing_bookings = BookingUnit.objects.filter(
                venue_unit=unit,
                start_datetime__date=target_dt,
                booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
            )

            # 🔹 Fetch active holds from Redis
            cache_key = f"venue_unit_{unit.id}_holds"
            active_holds = cache.get(cache_key, [])
            now_ts = timezone.now().timestamp()

            hold_ranges = []
            for hold in active_holds:
                if hold["expires_at"] < now_ts:
                    continue  # skip expired
                hold_start = datetime.fromtimestamp(hold["start_datetime"], tz=dt_timezone.utc).replace(tzinfo=None)
                hold_end = datetime.fromtimestamp(hold["end_datetime"], tz=dt_timezone.utc).replace(tzinfo=None)
                hold_ranges.append((hold_start, hold_end))

            # 1. Handle FULL_DAY Mode
            if policy.booking_mode == "FULL_DAY":
                # If any booking exists OR any hold overlaps the target date, mark booked
                is_booked = existing_bookings.exists() or any(
                    h_start.date() <= target_dt <= h_end.date() for h_start, h_end in hold_ranges
                )
                return Response({"date": target_date, "available": not is_booked, "mode": "FULL_DAY"})

            # (For Hourly and Fixed Slot, we must check operating hours)
            day_of_week = target_dt.weekday()
            operating_hours = unit.operating_hours.filter(day_of_week=day_of_week).first()
            
            if not operating_hours or operating_hours.is_closed:
                return Response({"date": target_date, "slots": [], "message": "Closed on this day","mode": policy.booking_mode})
                
            buffer_td = timedelta(minutes=policy.buffer_minutes)
            slots = []

            # 2. Handle FIXED_SLOT Mode
            if policy.booking_mode == "FIXED_SLOT":
                fixed_slots = unit.fixed_slots.filter(is_active=True)
                
                for f_slot in fixed_slots:
                    current_time = datetime.combine(target_dt, f_slot.start_time)
                    slot_end = datetime.combine(target_dt, f_slot.end_time)
                    
                    # DB bookings
                    is_booked = any(
                        ((b.start_datetime.replace(tzinfo=None) - buffer_td) < slot_end and 
                         (b.end_datetime.replace(tzinfo=None) + buffer_td) > current_time)
                        for b in existing_bookings
                    )

                    # 🔹 Holds
                    if any((current_time < h_end and slot_end > h_start) for h_start, h_end in hold_ranges):
                        is_booked = True
                    
                    slots.append({
                        "start": current_time.strftime("%H:%M"),
                        "end": slot_end.strftime("%H:%M"),
                        "available": not is_booked
                    })
                    
                return Response({"date": target_date, "slots": slots, "mode": "FIXED_SLOT"})

            # 3. Handle HOURLY Mode
            elif policy.booking_mode == "HOURLY":
                current_time = datetime.combine(target_dt, operating_hours.opening_time)
                closing_time = datetime.combine(target_dt, operating_hours.closing_time)
                
                if operating_hours.closing_time == datetime.strptime("00:00", "%H:%M").time():
                    closing_time += timedelta(days=1)
                
                blocked_ranges = []
                for b in existing_bookings:
                    b_start = b.start_datetime.replace(tzinfo=None) - buffer_td 
                    b_end = b.end_datetime.replace(tzinfo=None) + buffer_td
                    blocked_ranges.append((b_start, b_end))

                # 🔹 Add hold ranges
                blocked_ranges.extend(hold_ranges)

                while current_time < closing_time:
                    slot_end = current_time + timedelta(minutes=30)
                    
                    is_booked = any(
                        (current_time < b_end and slot_end > b_start)
                        for b_start, b_end in blocked_ranges
                    )
                    
                    slots.append({
                        "start": current_time.strftime("%H:%M"),
                        "end": slot_end.strftime("%H:%M"),
                        "available": not is_booked
                    })
                    
                    current_time = slot_end
                    
                return Response({"date": target_date, "slots": slots, "mode": "HOURLY"})
            
        except VenueUnit.DoesNotExist:
            return Response({"error": "Unit not found"}, status=status.HTTP_404_NOT_FOUND)


class BulkAvailabilityCalendarView(APIView):
    """
    Returns a dictionary of available/booked statuses for a specific date range.
    Optimized for FULL_DAY calendar rendering.
    """
    permission_classes = []  # Adjust based on your auth rules

    def get(self, request):
        unit_id = request.query_params.get('venue_unit')
        start_date_str = request.query_params.get('start_date')
        end_date_str = request.query_params.get('end_date')

        if not all([unit_id, start_date_str, end_date_str]):
            return Response({"error": "Missing parameters"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            unit = VenueUnit.objects.get(id=unit_id)
            policy = unit.booking_policy
            
            start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()

            # 1. Fetch ALL existing bookings for this unit in the date range
            existing_bookings = BookingUnit.objects.filter(
                venue_unit=unit,
                start_datetime__date__range=[start_dt, end_dt],
                booking__status__in=["PENDING_PAYMENT", "CONFIRMED"]
            ).values_list('start_datetime__date', flat=True)

            booked_dates = set(existing_bookings)

            # 2. Fetch active holds from Redis
            cache_key = f"venue_unit_{unit.id}_holds"
            active_holds = cache.get(cache_key, [])
            now_ts = timezone.now().timestamp()

            # Convert active holds into a set of dates
            hold_dates = set()
            for hold in active_holds:
                if hold["expires_at"] < now_ts:
                    continue  # skip expired
                hold_start = datetime.fromtimestamp(hold["start_datetime"], tz=dt_timezone.utc).date()
                hold_end = datetime.fromtimestamp(hold["end_datetime"], tz=dt_timezone.utc).date()
                # Add all days covered by the hold
                current = hold_start
                while current <= hold_end:
                    hold_dates.add(current)
                    current += timedelta(days=1)

            availability_dict = {}
            current_dt = start_dt

            # 3. Loop through the range and build the JSON dictionary
            while current_dt <= end_dt:
                date_str = current_dt.strftime("%Y-%m-%d")

                if policy.booking_mode == "FULL_DAY":
                    # Mark as booked if either DB booking OR Redis hold exists
                    is_available = (current_dt not in booked_dates) and (current_dt not in hold_dates)
                    availability_dict[date_str] = "available" if is_available else "booked"
                else:
                    pass  # Hourly mode not implemented

                current_dt += timedelta(days=1)

            return Response({
                "mode": policy.booking_mode,
                "statuses": availability_dict
            })

        except VenueUnit.DoesNotExist:
            return Response({"error": "Unit not found"}, status=status.HTTP_404_NOT_FOUND)



class CheckAvailabilityView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request):

        serializer = CheckAvailabilitySerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        venue_unit = VenueUnit.objects.get(
                id=serializer.validated_data["venue_unit"]
            )

        available = AvailabilityService.check_availability(

            venue_unit=venue_unit,

            start_datetime=serializer.validated_data[
                "start_datetime"
            ],

            end_datetime=serializer.validated_data[
                "end_datetime"
            ],

        )

        return Response(
            {
                "available": available
            },
            status=status.HTTP_200_OK,
        )


class CreateBookingHoldView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request):

        serializer = BookingHoldCreateSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )
        venue_unit = VenueUnit.objects.get(
                id=serializer.validated_data["venue_unit"]
            )

        booking_hold = BookingHoldService.create_hold(

            customer=request.user,
            
            venue_unit=venue_unit,

            start_datetime=serializer.validated_data[
                "start_datetime"
            ],

            end_datetime=serializer.validated_data[
                "end_datetime"
            ],

        )

        return Response(
            {
                "message": "Booking hold created successfully.",

                "booking_hold_id": booking_hold.id,

                "expires_at": booking_hold.expires_at,
            },
            status=status.HTTP_201_CREATED,
        )


class CreatePaymentOrderView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request):

        serializer = CreatePaymentOrderSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        hold_id = serializer.validated_data["booking_hold_id"]
        booking_hold = BookingHoldService.get_hold(hold_id)

        if not booking_hold:
            raise NotFound(detail="Booking hold not found or has expired.")

        if booking_hold.customer.id != request.user.id:
            raise PermissionDenied(detail="You do not have permission to use this hold.")   

        data = PaymentService.create_order(

            booking_hold=booking_hold,
        )

        return Response(
            data,
            status=status.HTTP_201_CREATED,
        )
    

class VerifyPaymentView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request):

        serializer = VerifyPaymentSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        hold_id = serializer.validated_data["booking_hold_id"]
        booking_hold = BookingHoldService.get_hold(hold_id)

        if not booking_hold:
            raise NotFound(detail="Booking hold not found or has expired.")

        if booking_hold.customer.id != request.user.id:
            raise PermissionDenied(detail="You do not have permission to use this hold.")
        

        payment = PaymentService.verify_signature(

            payment_id=serializer.validated_data[
                "payment_id"
            ],

            razorpay_payment_id=serializer.validated_data[
                "razorpay_payment_id"
            ],

            razorpay_signature=serializer.validated_data[
                "razorpay_signature"
            ],

        )

        booking = PaymentService.confirm_payment(

            payment=payment,

            booking_hold=booking_hold,

        )

        serializer = BookingDetailSerializer(
            booking
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )
    
class MyBookingListView(
    generics.ListAPIView
):

    serializer_class = BookingListSerializer

    permission_classes = [
        IsAuthenticated
    ]

    def get_queryset(self):

        return (
            Booking.objects
            .filter(
                customer=self.request.user
            )
            .select_related(
                "venue"
            )
            .prefetch_related(
                "venue__images"
            )
            .order_by("-created_at")
        )
    

class BookingDetailView(
    generics.RetrieveAPIView
):

    serializer_class = BookingDetailSerializer

    permission_classes = [
        IsAuthenticated
    ]

    lookup_field = "id"

    def get_queryset(self):

        return (
            Booking.objects
            .filter(
                customer=self.request.user
            )
            .select_related(
                "venue",
                "customer",
            )
            .prefetch_related(
                "booking_units",
                "payments",
                "status_history",
                "notes",
                "venue__images",
                "venue__categories",
            )
        )
    

class CancelBookingView(APIView):

    permission_classes = [
        IsAuthenticated
    ]

    def post(self, request, pk):

        serializer = BookingCancelSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        booking = get_object_or_404(

            Booking,

            id=pk,

            customer=request.user,
        )

        booking = BookingService.cancel_booking(

            booking=booking,

            cancelled_by=request.user,

            reason=serializer.validated_data[
                "cancellation_reason"
            ],

        )

        serializer = BookingDetailSerializer(
            booking
        )

        return Response(
            {
                "message": "Booking cancelled successfully.",
                "booking_id": booking.id,
                "status": booking.status,
            },
            status=status.HTTP_200_OK,
        )
    

class OwnerBookingListView(
    generics.ListAPIView
):

    serializer_class = OwnerBookingSerializer

    permission_classes = [
        IsAuthenticated,
        IsOwner,
    ]

    def get_queryset(self):

        return (
            Booking.objects
            .filter(
                venue__owner=self.request.user.owner_profile
            )
            .select_related(
                "customer",
                "venue",
            ).prefetch_related("booking_units")
            .order_by("-created_at")
        )
    
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = BookingFilter
    search_fields = ['id', 'customer_name','booking_number', 'customer_phone', 'customer_email','venue__name',
        'booking_units__venue_unit__name',]
    

class OwnerBookingDetailView(
    generics.RetrieveAPIView
):

    serializer_class = BookingDetailSerializer

    permission_classes = [
        IsAuthenticated,
        IsOwner,
    ]

    lookup_field = "id"

    def get_queryset(self):

        return (
            Booking.objects
            .filter(
                venue__owner=self.request.user.owner_profile
            )
            .select_related(
                "customer",
                "venue",
            )
            .prefetch_related(
                "booking_units",
                "payments",
                "status_history",
                "notes",
                "venue__images",
                "venue__categories",
            )
        )
    
class OwnerRescheduleBookingView(generics.UpdateAPIView):
    """
    Allows an owner to change the start and end datetime of a booking.
    Strictly validates availability before saving.
    """
    permission_classes = [IsAuthenticated]
    serializer_class = BookingRescheduleSerializer

    def get_queryset(self):
        # Ensure the owner can only reschedule bookings for their own venues
        return Booking.objects.filter(venue__owner=self.request.user.owner_profile)


class OwnerUpdateBookingStatusView(
    APIView
):

    permission_classes = [
        IsAuthenticated,
        IsOwner,
    ]

    def patch(self, request, pk):

        serializer = BookingStatusUpdateSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        booking = get_object_or_404(

            Booking,

            id=pk,

            venue__owner=request.user.owner_profile,
        )

        booking = BookingService.update_status(

            booking=booking,

            new_status=serializer.validated_data[
                "status"
            ],

            changed_by=request.user,

            remarks=serializer.validated_data.get(
                "remarks",
                "",
            ),

        )

        serializer = BookingDetailSerializer(
            booking
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )
    

class AdminBookingListView(
    generics.ListAPIView
):

    serializer_class = AdminBookingSerializer

    permission_classes = [
        IsAuthenticated,
        IsAdmin,
    ]

    queryset = (
        Booking.objects
        .select_related(
            "customer",
            "venue",
        )
        .order_by("-created_at")
    )


class AdminBookingDetailView(
    generics.RetrieveAPIView
):

    serializer_class = BookingDetailSerializer

    permission_classes = [
        IsAuthenticated,
        IsAdmin,
    ]

    queryset = (
        Booking.objects
        .select_related(
            "customer",
            "venue",
        )
        .prefetch_related(
            "booking_units",
            "payments",
            "status_history",
            "notes",
            "venue__images",
            "venue__category",
        )
    )

    lookup_field = "id"



class PaymentDetailView(
    generics.RetrieveAPIView
):

    serializer_class = PaymentSerializer

    permission_classes = [
        IsAuthenticated,
    ]

    lookup_field = "id"

    def get_queryset(self):

        if self.request.user.is_staff:

            return Payment.objects.select_related(
                "booking"
            )

        return Payment.objects.filter(
            booking__customer=self.request.user
        ).select_related(
            "booking"
        )


class CreateRefundView(
    APIView
):

    permission_classes = [
        IsAuthenticated,
        IsAdmin,
    ]

    def post(self, request):

        serializer = CreateRefundSerializer(
            data=request.data
        )

        serializer.is_valid(
            raise_exception=True
        )

        refund = PaymentService.create_refund(

            payment_id=serializer.validated_data[
                "payment_id"
            ],

            refund_amount=serializer.validated_data[
                "refund_amount"
            ],

            reason=serializer.validated_data[
                "reason"
            ],

        )

        serializer = RefundSerializer(
            refund
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )




class OwnerDashboardStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        owner_profile = request.user.owner_profile
        now = timezone.now()
        today = now.date()

        total_venues = Venue.objects.filter(owner=owner_profile).count()
        owner_bookings = Booking.objects.filter(venue__owner=owner_profile)

        # 1. Revenue & Arrivals
        today_arrivals = owner_bookings.filter(
            status__in=['CONFIRMED', 'COMPLETED'],
            booking_date=today
        ).count()

        current_month_revenue = owner_bookings.filter(
            status__in=['CONFIRMED', 'COMPLETED'],
            created_at__year=now.year,
            created_at__month=now.month
        ).aggregate(total=Sum('total_amount'))['total'] or 0.00

        # 2. Cancellations & Refunds
        cancelled_bookings = owner_bookings.filter(status__in=['CANCELLED', 'REJECTED'])
        
        cancelled_this_month = cancelled_bookings.filter(
            updated_at__year=now.year,
            updated_at__month=now.month
        ).count()

        # Assuming cancelled bookings represent lost/refunded revenue
        refunded_amount_month = cancelled_bookings.filter(
            updated_at__year=now.year,
            updated_at__month=now.month
        ).aggregate(total=Sum('advance_amount'))['total'] or 0.00

        # 3. Recent Cancellations List
        recent_cancellations = cancelled_bookings.order_by('-updated_at')[:5]
        recent_cancelled_data = [
            {
                "id": str(b.id),
                "booking_number": b.booking_number,
                "customer_name": b.customer_name,
                "venue_name": b.venue.name,
                "cancelled_at": b.updated_at,
                "refund_amount": str(b.advance_amount or 0),
                "status": b.status
            } for b in recent_cancellations
        ]

        # 4. Chart Data
        six_months_ago = now - timedelta(days=6*30)
        chart_qs = owner_bookings.filter(
            status__in=['CONFIRMED', 'COMPLETED'],
            created_at__gte=six_months_ago
        ).annotate(month=TruncMonth('created_at')).values('month').annotate(
            revenue=Sum('total_amount')
        ).order_by('month')

        chart_data = [{"name": entry['month'].strftime("%b"), "total": float(entry['revenue'] or 0)} for entry in chart_qs]

        return Response({
            "kpis": {
                "total_venues": total_venues,
                "today_arrivals": today_arrivals,
                "total_revenue_month": float(current_month_revenue),
                "cancelled_this_month": cancelled_this_month,
                "refunded_amount_month": float(refunded_amount_month)
            },
            "recent_cancellations": recent_cancelled_data,
            "revenue_chart_data": chart_data
        })