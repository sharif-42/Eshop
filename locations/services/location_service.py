from locations.exceptions import DistrictNotFoundException, DivisionNotFoundException
from locations.models import Area, District, Division


class LocationService:
    """Active divisions, districts and areas. An inactive one hides everything under it."""

    def get_divisions(self):
        return Division.objects.filter(is_active=True)

    def get_division_districts(self, division_code):
        """Active districts of an active division; raises DivisionNotFoundException otherwise."""
        division = Division.objects.filter(code=division_code, is_active=True).first()
        if division is None:
            raise DivisionNotFoundException(message=f"Division Not Found with code: '{division_code}'")
        return division.districts.filter(is_active=True)

    def get_district_areas(self, district_code):
        """Active areas of an active district in an active division; raises DistrictNotFoundException otherwise."""
        district = District.objects.filter(code=district_code, is_active=True, division__is_active=True).first()
        if district is None:
            raise DistrictNotFoundException(message=f"District Not Found with code: '{district_code}'")
        return district.areas.filter(is_active=True)

    def get_selectable_area(self, code):
        """The area with this code if it can be chosen for an address (it and its parents are active), else None."""
        return (
            Area.objects.select_related("district__division")
            .filter(code=code, is_active=True, district__is_active=True, district__division__is_active=True)
            .first()
        )
