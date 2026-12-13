from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.generics import GenericAPIView
from rest_framework.mixins import CreateModelMixin, DestroyModelMixin,UpdateModelMixin,ListModelMixin
from django_filters.rest_framework import DjangoFilterBackend

from apps.venues.models import Venue,VenueCategory

from apps.venues.serializers import (
    VenueApprovalSerializer,
    VenueCategorySerializer,

)

from apps.venues.permissions import (
    IsAdmin,
)

from rest_framework.response import Response
from rest_framework.views import APIView


class ApproveVenueView(
    generics.UpdateAPIView
):

    serializer_class = VenueApprovalSerializer

    permission_classes = [
        IsAdmin
    ]

    queryset = Venue.objects.all()

class VenueCategoryCreateDeleteView(GenericAPIView, CreateModelMixin, DestroyModelMixin,UpdateModelMixin,ListModelMixin):
    queryset = VenueCategory.objects.all()
    serializer_class = VenueCategorySerializer
    
    def get(self, request, *args, **kwargs):
        return self.list(request, *args, **kwargs)
    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        return self.destroy(request, *args, **kwargs)
    def patch(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)