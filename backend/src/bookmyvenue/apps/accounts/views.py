from django.shortcuts import render, get_object_or_404
from rest_framework import status
from rest_framework.generics import (CreateAPIView,RetrieveUpdateAPIView,ListAPIView,UpdateAPIView,)
from rest_framework.permissions import (AllowAny,IsAuthenticated,)
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import generics, mixins

from .models import (OwnerApplication,OwnerProfile,CustomerProfile)

from .serializers import (RegisterSerializer,CustomerProfileSerializer,OwnerApplicationSerializer,
                          OwnerApplicationDetailSerializer,ChangePasswordSerializer,OwnerProfileSerializer)

from .permissions import IsAdmin


# Create your views here.

class RegisterView(CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

class LogoutView(APIView):
    # Only authenticated users can log out
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        try:
            # Get the refresh token from the request body
            refresh_token = request.data.get("refresh")
            
            if not refresh_token:
                return Response(
                    {"error": "Refresh token is required"}, 
                    status=status.HTTP_400_BAD_REQUEST
                )

            # Instantiate the token and blacklist it
            token = RefreshToken(refresh_token)
            token.blacklist()

            return Response(
                {"message": "Successfully logged out."}, 
                status=status.HTTP_205_RESET_CONTENT
            )
            
        except Exception as e:
            return Response(
                {"error": "Token is invalid or expired"}, 
                status=status.HTTP_400_BAD_REQUEST
            )

class CustomerProfileView(RetrieveUpdateAPIView):
    serializer_class = CustomerProfileSerializer
    permission_classes = [IsAuthenticated]
    
    # Required to accept image file uploads via FormData
    parser_classes = [MultiPartParser, FormParser] 

    def get_object(self):
        # Automatically fetch or create the profile for the logged-in user.
        # get_or_create acts as a safety net in case a profile wasn't created via signals.
        profile, created = CustomerProfile.objects.get_or_create(user=self.request.user)
        return profile

# class ApplyOwnerView(CreateAPIView):
#     serializer_class = OwnerApplicationSerializer
#     permission_classes = [IsAuthenticated]

#     def perform_create(self, serializer):
#         serializer.save(
#             user=self.request.user
#         )

class ApplyOwnerView(mixins.CreateModelMixin,
                     mixins.RetrieveModelMixin,
                     generics.GenericAPIView):
    serializer_class = OwnerApplicationSerializer
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        user = request.user
    
    # 1. Check if the application already exists
        if OwnerApplication.objects.filter(user=user).exists():
            return Response(
                {"detail": "You have already submitted an owner application."},
                status=status.HTTP_400_BAD_REQUEST # Or HTTP_409_CONFLICT
            )
        return self.create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def get_object(self):
        # safer: returns 404 instead of crashing
        return get_object_or_404(OwnerApplication, user=self.request.user)


class OwnerApplicationListView(ListAPIView):
    queryset = OwnerApplication.objects.all()
    serializer_class = OwnerApplicationDetailSerializer
    permission_classes = [IsAdmin]


class ApproveOwnerApplicationView(UpdateAPIView):
    permission_classes = [IsAdmin]

    queryset = OwnerApplication.objects.all()

    def update(self, request, *args, **kwargs):

        application = self.get_object()

        if application.application_status == "APPROVED":
            return Response(
                {"detail": "Already approved"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        OwnerProfile.objects.create(
            user=application.user,
            application=application,
            business_name=application.business_name,
            owner_name=application.owner_name,
            business_email=application.business_email,
            business_phone=application.business_phone,
            gst_number=application.gst_number,
            pan_number=application.pan_number,
        )

        application.application_status = "APPROVED"
        application.save()

        application.user.is_owner = True
        application.user.save()

        return Response(
            {"detail": "Owner approved"},
            status=status.HTTP_200_OK,
        )
    
class RejectOwnerApplicationView(UpdateAPIView):
    permission_classes = [IsAdmin]

    queryset = OwnerApplication.objects.all()

    def update(self, request, *args, **kwargs):

        application = self.get_object()

        reason = request.data.get(
            "rejection_reason",
            ""
        )

        application.application_status = "REJECTED"
        application.rejection_reason = reason
        application.save()

        return Response(
            {"detail": "Application rejected"},
            status=status.HTTP_200_OK,
        )





class OwnerProfileView(generics.RetrieveUpdateAPIView):
    """
    GET: Retrieves the logged-in user's OwnerProfile.
    PATCH/PUT: Updates the profile (supports image uploads).
    """
    serializer_class = OwnerProfileSerializer
    permission_classes = [IsAuthenticated]
    
    # Crucial for accepting Image uploads via FormData
    parser_classes = [MultiPartParser, FormParser]

    def get_object(self):
        # Dynamically fetch the profile for the currently authenticated user
        try:
            return self.request.user.owner_profile
        except OwnerProfile.DoesNotExist:
            from rest_framework.exceptions import NotFound
            raise NotFound("Owner profile does not exist for this user.")


# --- 2. Change Password View ---
class ChangePasswordView(generics.GenericAPIView):
    """
    POST: Verifies old password and sets a new one.
    """
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        old_password = serializer.validated_data.get("old_password")
        new_password = serializer.validated_data.get("new_password")

        # 1. Verify the old password
        if not user.check_password(old_password):
            return Response(
                {"detail": "Incorrect current password. Please try again."}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        # 2. Set the new password
        user.set_password(new_password)
        user.save()

        return Response(
            {"detail": "Password updated successfully."}, 
            status=status.HTTP_200_OK
        )
