from rest_framework import generics
from rest_framework.response import Response

from locations.rest_apis.serializers import AreaSerializer, DistrictSerializer, DivisionSerializer
from locations.services import LocationService


class _LocationListApiView(generics.ListAPIView):
    """Short, unpaginated lists, ordered by name."""
    pagination_class = None
    service_class = LocationService

    def get_locations(self, service, **kwargs):
        raise NotImplementedError

    def list(self, request, *args, **kwargs):
        locations = self.get_locations(self.service_class(), **kwargs)
        return Response(self.get_serializer(locations, many=True).data)


class DivisionListApiView(_LocationListApiView):
    serializer_class = DivisionSerializer

    def get_locations(self, service, **kwargs):
        return service.get_divisions()


class DistrictListApiView(_LocationListApiView):
    serializer_class = DistrictSerializer

    def get_locations(self, service, **kwargs):
        return service.get_division_districts(kwargs["code"])


class AreaListApiView(_LocationListApiView):
    serializer_class = AreaSerializer

    def get_locations(self, service, **kwargs):
        return service.get_district_areas(kwargs["code"])
