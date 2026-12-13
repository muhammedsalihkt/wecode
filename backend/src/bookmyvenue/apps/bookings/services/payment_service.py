from decimal import Decimal
from django.utils import timezone
from django.conf import settings
from django.db import transaction

from apps.bookings.models import (
    Payment,
    Refund,
    BookingStatusHistory
)

from apps.bookings.gateways import RazorpayClient

from .booking_hold_service import (
    BookingHoldService,
)

from .booking_service import BookingService


from apps.bookings.exceptions import (
    BookingHoldExists,
    PaymentNotFound,
    PaymentAlreadyProcessed,
    PaymentVerificationFailed,
    RefundNotAllowed,
    PaymentAlreadyRefunded,
    InvalidRefundAmount,
)




class PaymentService:
    @classmethod
    @transaction.atomic
    def create_order(
        cls,
        *,
        booking_hold,
    ):
        
        if booking_hold is None:
            raise BookingHoldExists(
                detail="Booking hold not found."
            )

        if BookingHoldService.is_expired(booking_hold):
            raise BookingHoldExists(
                detail="Booking hold expired."
            )
        
        # 1. Extract Unit, Pricing, and Booking Mode
        venue_unit = booking_hold.venue_unit
        pricing = venue_unit.pricing
        booking_mode = venue_unit.booking_policy.booking_mode

        # --- DYNAMIC PRICING LOGIC ---
        if booking_mode == "HOURLY":
            # Calculate exact duration in seconds
            duration_seconds = (booking_hold.end_datetime - booking_hold.start_datetime).total_seconds()
            
            # Find the total number of 30-minute blocks (1800 seconds = 30 minutes)
            # Using integer division (//) to get whole blocks, then casting to Decimal for safe math
            total_blocks = Decimal(str(int(duration_seconds // 1800)))
            
            # Multiply base price by the number of blocks chosen
            calculated_base_price = pricing.base_price * total_blocks
        else:
            # FULL_DAY or FIXED_SLOT just use the flat base price
            calculated_base_price = pricing.base_price

        # 2. Calculate Total Amount
        total_amount = (
            calculated_base_price
            + pricing.security_deposit
        )

        # 3. Calculate Advance Payment
        payable_amount = (
            total_amount
            * Decimal(pricing.advance_payment_percentage)
            / Decimal("100")
        )
        # -----------------------------

        razorpay_amount = int(payable_amount * 100)

        receipt = str(booking_hold.id)

        client = RazorpayClient.get_client()

        order = client.order.create(
            {
                "amount": razorpay_amount,
                "currency": "INR",
                "receipt": receipt,
                "payment_capture": 1,
            }
        )

        payment = Payment.objects.create(
            booking=None,
            razorpay_order_id=order["id"],
            amount=payable_amount,
            currency="INR",
            status="CREATED",
        )

        return {
            "payment_id": payment.id,
            "razorpay_order_id": order["id"],
            "amount": razorpay_amount,
            "currency": "INR",
            "key": settings.RAZORPAY_KEY_ID,
            "receipt": receipt,
        }


    @classmethod
    @transaction.atomic
    def verify_signature(
        cls,
        *,
        payment_id,
        razorpay_payment_id,
        razorpay_signature,
    ):
        

        payment = (
            Payment.objects
            .select_for_update()
            .filter(id=payment_id)
            .first()
        )

        if payment is None:
            raise PaymentNotFound()

        if payment.booking:
            return payment

        client = RazorpayClient.get_client()

        params = {
            "razorpay_order_id": payment.razorpay_order_id,
            "razorpay_payment_id": razorpay_payment_id,
            "razorpay_signature": razorpay_signature,
        }

        try:

            client.utility.verify_payment_signature(
                params
            )

        except Exception:

            payment.status = "FAILED"

            payment.save(
                update_fields=["status"]
            )

            raise PaymentVerificationFailed()

        payment.razorpay_payment_id = razorpay_payment_id

        payment.razorpay_signature = razorpay_signature

        payment.status = "SUCCESS"

        payment.paid_at = timezone.now()

        payment.save(
            update_fields=[
                "razorpay_payment_id",
                "razorpay_signature",
                "status",
                "paid_at",
            ]
        )

        return payment
    

    @classmethod
    @transaction.atomic
    def confirm_payment(
        cls,
        *,
        payment,
        booking_hold,
    ):
       

        if payment is None:
            raise PaymentNotFound()

        # Prevent duplicate booking creation
        if payment.booking is not None:
            return payment.booking

        # Payment must already be successful
        if payment.status != "SUCCESS":
            raise PaymentAlreadyProcessed(
                detail="Payment has not been completed."
            )

        # Validate booking hold
        if booking_hold is None:
            raise BookingHoldExists(
                detail="Booking hold not found."
            )

        if BookingHoldService.is_expired(
            booking_hold
        ):
            raise BookingHoldExists(
                detail="Booking hold has expired."
            )

        # Create Booking
        booking = BookingService.create_booking(

            customer=booking_hold.customer,

            venue=booking_hold.venue_unit.venue,

            booking_hold=booking_hold,

            customer_name=booking_hold.customer.full_name,

            customer_email=booking_hold.customer.email,

            customer_phone=booking_hold.customer.phone_number,

        )

        # Attach booking to payment
        payment.booking = booking

        payment.save(
            update_fields=[
                "booking",
            ]
        )

        return booking

    @classmethod
    @transaction.atomic
    def create_refund(
        cls,
        *,
        payment_id,
        refund_amount,
        reason,
    ):
        
        payment = (
            Payment.objects
            .select_for_update()
            .get(id=payment_id)
        )

        if payment.status != "SUCCESS":
            raise RefundNotAllowed(
                detail="Only successful payments can be refunded."
            )
                
        if Refund.objects.filter(
            payment=payment,
            status="SUCCESS",
        ).exists():
           raise PaymentAlreadyRefunded()


        if refund_amount <= 0:
            raise InvalidRefundAmount()

        if refund_amount > payment.amount:
            raise InvalidRefundAmount()


        client = RazorpayClient.get_client()

        refund = client.payment.refund(
            payment.razorpay_payment_id,
            {
                "amount": int(
                    Decimal(refund_amount) * 100
                ),
                "speed": "normal",
                "notes": {
                    "reason": reason
                }
            }
        )


        refund_obj = Refund.objects.create(

            payment=payment,

            refund_amount=refund_amount,

            reason=reason,

            razorpay_refund_id=refund["id"],

            status="SUCCESS",
        )


        payment.status = "REFUNDED"

        payment.save(
            update_fields=["status"]
        )


        booking = payment.booking

        booking.status = "REFUNDED"

        booking.save(
            update_fields=["status"]
        )


        BookingStatusHistory.objects.create(

            booking=payment.booking,

            old_status="CANCELLED",

            new_status="REFUNDED",

            changed_by=None,

            remarks=reason,
        )

        return refund_obj



    @staticmethod
    def get_payment(
        payment_id,
    ):

        return Payment.objects.filter(
            id=payment_id
        ).first()


    @staticmethod
    def get_by_order_id(
        order_id,
    ):

        return Payment.objects.filter(
            razorpay_order_id=order_id
        ).first()


    @staticmethod
    def get_by_payment_id(
        payment_id,
    ):

        return Payment.objects.filter(
            razorpay_payment_id=payment_id
        ).first()



    @staticmethod
    def payment_exists(
        order_id,
    ):

        return Payment.objects.filter(
            razorpay_order_id=order_id
        ).exists()


    @staticmethod
    def update_payment_status(
        payment,
        status,
    ):

        payment.status = status

        payment.save(
            update_fields=["status"]
        )

        return payment


    @classmethod
    def mark_failed(
        cls,
        payment,
    ):

        return cls.update_payment_status(
            payment,
            "FAILED",
        )
    

    @classmethod
    def mark_success(
        cls,
        payment,
        razorpay_payment_id,
        razorpay_signature,
    ):

        payment.razorpay_payment_id = (
            razorpay_payment_id
        )

        payment.razorpay_signature = (
            razorpay_signature
        )

        payment.status = "SUCCESS"

        payment.paid_at = timezone.now()

        payment.save(
            update_fields=[
                "razorpay_payment_id",
                "razorpay_signature",
                "status",
                "paid_at",
            ]
        )

        return payment


    @staticmethod
    def payment_details(
        payment_id,
    ):

        payment = Payment.objects.select_related(
            "booking"
        ).filter(
            id=payment_id
        ).first()

        if payment is None:
            raise PaymentNotFound()

        return {

            "payment_id": str(
                payment.id
            ),

            "booking_number": (
                payment.booking.booking_number
                if payment.booking
                else None
            ),

            "amount": payment.amount,

            "status": payment.status,

            "currency": payment.currency,

            "paid_at": payment.paid_at,
        }



    @staticmethod
    def can_refund(
        payment,
    ):

        return (
            payment.status == "SUCCESS"
            and payment.booking is not None
        )


