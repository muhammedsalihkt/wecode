from django.contrib.auth import authenticate
from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import OwnerProfile

from .models import (
    User,
    OwnerApplication,
    CustomerProfile,
)


User = get_user_model()

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8
    )

    class Meta:
        model = User

        fields = (
            "email",
            "password",
            "first_name",
            "last_name",
            "phone_number",
        )

    def create(self, validated_data):
        password = validated_data.pop("password")

        user = User.objects.create_user(
            password=password,
            **validated_data
        )

        return user

# class LoginSerializer(serializers.Serializer):
#     email = serializers.EmailField()
#     password = serializers.CharField(
#         write_only=True
#     )

#     def validate(self, attrs):
#         email = attrs.get("email")
#         password = attrs.get("password")

#         user = authenticate(
#             username=email,
#             password=password
#         )

#         if not user:
#             raise serializers.ValidationError(
#                 "Invalid email or password."
#             )

#         if not user.is_active:
#             raise serializers.ValidationError(
#                 "Account is disabled."
#             )

#         attrs["user"] = user

#         return attrs
    

class CustomerProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source='user.email', read_only=True)
    
    first_name = serializers.CharField(source='user.first_name')
    last_name = serializers.CharField(source='user.last_name')
    application_status = serializers.SerializerMethodField()

    class Meta:
        model = CustomerProfile
        fields = [
            'id', 
            'user', 
            'email', 
            'first_name', 
            'last_name',
            'profile_image', 
            'date_of_birth', 
            'gender', 
            'default_city', 
            'default_district',
            'application_status', 
        ]
        
        read_only_fields = ['id', 'user']

    def get_application_status(self, obj):
        # 'obj' is the CustomerProfile instance.
        # We use hasattr() to safely check if the reverse OneToOne relationship exists
        if hasattr(obj.user, 'owner_application'):
            return obj.user.owner_application.application_status
        
        # Return None (or a custom string like "NOT_APPLIED") if they haven't submitted one
        return None

    def update(self, instance, validated_data):
        # 1. Safely pull out the nested 'user' data (first_name, last_name)
        # If 'user' isn't in the request payload, it defaults to an empty dictionary
        user_data = validated_data.pop('user', {})

        # 2. Update the CustomerProfile model with the remaining validated_data
        # (This handles profile_image, date_of_birth, gender, etc.)
        instance = super().update(instance, validated_data)

        # 3. If there was user data (first_name or last_name), update the User model
        if user_data:
            user_instance = instance.user
            for attr, value in user_data.items():
                setattr(user_instance, attr, value)
            user_instance.save()

        return instance


class OwnerApplicationSerializer(serializers.ModelSerializer):

    class Meta:
        model = OwnerApplication

        exclude = (
            "reviewed_by",
            "reviewed_at",
        )

        read_only_fields = (
            "user",
            "application_status",
            "submitted_at",
            "rejection_reason",
        )

    def create(self, validated_data):

        application = OwnerApplication.objects.create(**validated_data)

        return application
    
class OwnerApplicationDetailSerializer(serializers.ModelSerializer):

    class Meta:
        model = OwnerApplication

        fields = "__all__"




class OwnerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerProfile
        # We only expose the fields needed for this specific settings tab
        fields = ['owner_name', 'business_email', 'business_phone', 'bio', 'profile_image']
        
    def update(self, instance, validated_data):
        # Optional: You can add extra validation here if needed
        return super().update(instance, validated_data)


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True, min_length=8)