from pytest_factoryboy import register

from locations.tests.factories import AreaFactory, DistrictFactory, DivisionFactory

register(DivisionFactory)
register(DistrictFactory)
register(AreaFactory)
